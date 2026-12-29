"""Private MDC callback journal. Nothing on the quote path adds to the bar path."""

from datetime import datetime

from .channel import Error
from .models import TZ

SCHEMA = """
CREATE TABLE IF NOT EXISTS feed_tape(
 seq INTEGER PRIMARY KEY, request_id INTEGER NOT NULL, received_us INTEGER NOT NULL,
 state TEXT, flags INTEGER, changed TEXT, trade_date INTEGER, trade_clock INTEGER,
 price REAL, size INTEGER, total INTEGER, advance INTEGER, decision TEXT NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS once_per_total ON feed_tape(total)
 WHERE decision IN ('ACCEPT','JUMP');
CREATE INDEX IF NOT EXISTS by_exchange_clock ON feed_tape(trade_date,trade_clock);
CREATE TABLE IF NOT EXISTS candle_tape(
 seq INTEGER PRIMARY KEY, request_id INTEGER, received_us INTEGER,
 label_date INTEGER, label_time INTEGER, o REAL, h REAL, l REAL, c REAL, v INTEGER, flags INTEGER);
CREATE TABLE IF NOT EXISTS join_bars(
 request_id INTEGER, start INTEGER, o REAL, h REAL, l REAL, c REAL, v INTEGER,
 flags INTEGER, decision TEXT, PRIMARY KEY(request_id,start));
"""


class Journal:
    """Single writer, bounded batching. Use the arrival order, never a price/time set."""

    def __init__(self, book, cursor, now, opening, closing):
        self.book, self.cursor, self.db = book, cursor, book.db
        self.db.executescript(SCHEMA)
        self.start, self.end = opening, closing
        self.joins = {int(now) // 60 * 60}
        self.quotes, self.bars = [], []
        self.last_flush = now
        previous = self.db.execute(
            "SELECT trade_date,trade_clock,total FROM feed_tape WHERE decision IN ('ACCEPT','JUMP') "
            "ORDER BY seq DESC LIMIT 1").fetchone()
        if previous and previous[2] > cursor.volume:
            cursor.last, cursor.volume = previous[:2], previous[2]
        self.first = True

    def _boundary(self, received):
        self.joins.add(int(received) // 60 * 60)

    def quote(self, tick, fields, received, recent):
        before = self.cursor.volume
        total = tick.total_volume
        if tick.state == "BASELINE" or self.first:
            self._boundary(received)
        advance = total - before if before >= 0 and type(total) is int else None
        accepted = False
        try:
            accepted = self.cursor.accept(tick, datetime.fromtimestamp(received, TZ), recent)
            if accepted:
                self.first = False
                # If a delivery summarizes multiple executions, never convert
                # the entire increase into trades at the last quoted price.
                decision = "ACCEPT" if advance == tick.volume else "JUMP"
            elif tick.state == "BASELINE":
                decision = "BASELINE"
            elif tick.state == "DUPLICATE" or tick.state == "TRADE_UPDATE" and total == before:
                decision = "DUPLICATE"
            elif tick.state == "NO_TRADE":
                decision = "NO_TRADE"
            else:
                decision = "REJECT"
        except Error:
            decision = "REJECT"
            raise
        finally:
            self.quotes.append((self.book.current, int(received * 1e6), tick.state, fields.get("_flags"),
                                ",".join(fields.get("_updated", ())), tick.date, tick.time, tick.price,
                                tick.volume, total, advance, decision))
            self.flush(received)
        return accepted

    def candles(self, rows, received):
        for row in rows:
            if len(row) != 8:
                raise Error("無法記錄 MDC 分 K 回呼。")
            self.bars.append((self.book.current, int(received * 1e6), *row))
            self.flush(received)

    def flush(self, now=None):
        if now is not None and now - self.last_flush < .75 and len(self.quotes) + len(self.bars) < 128:
            return
        if self.quotes or self.bars:
            with self.db:
                self.db.executemany("INSERT INTO feed_tape VALUES(NULL,?,?,?,?,?,?,?,?,?,?,?,?)", self.quotes)
                self.db.executemany("INSERT INTO candle_tape VALUES(NULL,?,?,?,?,?,?,?,?,?,?)", self.bars)
            self.quotes.clear()
            self.bars.clear()
        if now is not None:
            self.last_flush = now

    def put(self, rows, received, store):
        """A live close on a join minute is evidence only, pending finite history."""
        self.flush()
        safe, held = [], []
        for row in rows:
            bar = store.decode(row, self.book.left, None, int(received))
            if bar is not None and (bar.state != "CLOSED" or not self.start <= bar.start < self.end):
                raise Error("分 K 超出訂閱時段或狀態不符。")
            if bar is not None and row[-1] & 16 and bar.start in self.joins:
                held.append((self.book.current, bar.start, *bar.ohlcv(), row[-1], "PENDING"))
            else:
                safe.append(row)
        with self.db:
            for values in held:
                previous = self.db.execute("SELECT o,h,l,c,v FROM join_bars WHERE request_id=? AND start=?",
                                           values[:2]).fetchone()
                if previous and previous != values[2:7]:
                    raise Error("同一段訂閱的接點分鐘出現不同收盤版本。")
                self.db.execute("INSERT OR IGNORE INTO join_bars VALUES(?,?,?,?,?,?,?,?,?)", values)
        changes = self.book.put(safe, int(received), session=(self.start, self.end)) if safe else []
        with self.db:
            for bar, flags, _ in changes:
                if flags & 32:
                    resolve(self.db, bar)
        return changes


def resolve(db, bar):
    """Record a comparison only. Historical bar ownership stays in Book.merge."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='join_bars'").fetchone():
        return
    db.execute("""UPDATE join_bars SET decision=CASE
                  WHEN o<>? OR h<>? OR l<>? OR c<>? THEN 'PRICE_DIFFERENT'
                  WHEN v<>? THEN 'VOLUME_DIFFERENT' ELSE 'MATCH' END
                  WHERE start=? AND decision='PENDING'""", (*bar.ohlcv(), bar.start))


def check_session(book, opening, closing):
    # One contract and a single session per journal, including restarts.
    if book.db.execute("SELECT 1 FROM minutes WHERE start<? OR start>=? LIMIT 1",
                       (opening, closing)).fetchone():
        raise Error("資料夾含其他時段，請改用另一個資料夾。")
    with book.db:
        book.db.execute("CREATE TABLE IF NOT EXISTS feed_window(id INTEGER PRIMARY KEY, opening, closing)")
        book.db.execute("INSERT OR IGNORE INTO feed_window VALUES(1,?,?)", (opening, closing))
        if book.db.execute("SELECT opening,closing FROM feed_window WHERE id=1").fetchone() != (opening, closing):
            raise Error("該逐筆紀錄屬於其他交易時段。")
