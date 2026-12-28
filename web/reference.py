"""與命令列相同的靜態目錄。停用 JavaScript 時仍可用瀏覽器尋找和展開。"""

from html import escape

from reference.catalog import ENTRIES, KINDS, LEVELS, PAGES


def options(labels):
    return "".join(f'<option value="{k}">{v}</option>' for k, v in labels.items())


def card(entry):
    e = entry
    a, b = e.labels
    key = escape(e.name)
    return f"""<details id="{e.anchor}" data-name="{key}" data-api="{e.api}" data-kind="{e.kind}"
      data-level="{e.level}" data-value="{escape(e.result)}">
      <summary><span>{e.api}</span><code>{key}</code><small>{KINDS[e.kind]}</small><b>{LEVELS[e.level]}</b></summary>
      <div class="api-info">
        <dl><dt>{a}</dt><dd>{escape(e.args)}</dd><dt>{b}</dt><dd>{escape(e.result)}</dd></dl>
        <p>{escape(e.note)}</p>
        <div><span>{escape(e.source)}</span><a href="{e.page}.html">{PAGES[e.page]} →</a>
        <button type="button" data-copy-name hidden>複製名稱</button></div>
      </div>
    </details>"""


def directory():
    shortcuts = [("QINV", "國內未平倉"), ("QBalF", "國外權益"), ("mdca_history_request", "歷史 K 線"), ("-9", "錯誤 −9"),
                 ("OnSorTaskResultEvent", "查詢回呼"), ("RPT:TwfDeal", "成交回報")]
    picks = "".join(f'<button type="button" data-term="{k}">{v}</button>' for k, v in shortcuts)
    return f"""<section id="api-index" aria-label="SOR 和 MDC 指令查詢">
    <div class="api-filter" hidden>
      <div class="api-search"><label for="api-term">查指令、欄位或代碼</label>
      <button type="button" id="api-reset">清除條件</button></div>
      <input type="search" id="api-term" placeholder="例如 QBal、OQTY、-9" autocomplete="off" spellcheck="false">
      <div class="api-filters">
        <label>介面<select id="api-vendor"><option value="">全部介面</option>{options(dict(MDC="MDC", SOR="SOR"))}</select></label>
        <label>分類<select id="api-kind"><option value="">全部分類</option>{options(KINDS)}</select></label>
        <label>教材範圍<select id="api-level"><option value="">全部範圍</option>{options(LEVELS)}</select></label>
      </div>
      <div class="api-picks">{picks}</div>
    </div>
    <output id="api-count" aria-live="polite">共 {len(ENTRIES)} 筆。展開項目閱讀，或用瀏覽器搜尋。</output>
    <div class="api-rows">{''.join(card(e) for e in ENTRIES)}</div>
    <button type="button" id="api-more" hidden>再顯示 12 筆</button>
    </section>"""
