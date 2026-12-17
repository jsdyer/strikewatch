"""The bargaining ledger is distinct from the curated walkouts on the history page."""
from datetime import date
import json
from settlements import BASE, TOTALS, validate


def render_ledger(data, base):
    validate(data)
    records = data['records']
    index = {r['id']:r for r in records}
    if (index['13008-10']['employer'] != 'Air Canada'
            or index['13008-10']['unit'] != 'Pursers and flight attendants'
            or not index['00506-15'].get('previous') or '13123-09' not in index):
        raise ValueError('Review featured settlement links')
    edition = date.fromisoformat(data['asOf']).strftime('%b %-d, %Y')
    start = date.fromisoformat(min(r['settled'] for r in records)).strftime('%b %Y')
    end = date.fromisoformat(max(r['settled'] for r in records)).strftime('%b %Y')
    payload = json.dumps(data, ensure_ascii=False, separators=(',',':')).replace('<', r'\u003c')
    sources = data['sources']
    description = (f'{len(records)} major Canadian wage settlements from {start} to {end}. '
                   'Federal wage tables cover bargaining units with at least 500 employees.')
    html = f'''<section class="card ledger" id="bargaining" aria-labelledby="ledger-title">
      <div class="between"><h2 id="ledger-title">Bargaining Ledger</h2><span class="note">Federal edition · {edition}</span></div>
      <p>{description} These agreements include deals reached without a strike.
      <a href="#archive">See documented walkouts separately ↑</a></p>
      <div id="ledger-tools" hidden>
        <div class="row shortcuts" aria-label="Featured settlements">
          <a href="#deal-00506-15">Metro Ontario</a><a href="#deal-13008-10">Air Canada</a>
          <a href="#deal-13123-09">Canada Post</a><a href="#sectors">Compare industries ↓</a>
        </div>
        <details id="deal-filters" open>
        <summary>Find an agreement</summary>
        <div class="controls">
          <label>Employer, job, union or file<input type="search" id="deal-search" placeholder="Try letter carriers or CUPE" autocomplete="off"></label>
          <label>Industry<select id="deal-industry"><option value="">All industries</option></select></label>
          <label>Previous agreement<select id="deal-previous"><option value="">Show all deals</option><option value="linked">With verified prior expiry</option></select></label>
          <button type="button" class="plain" id="deal-reset">Clear filters</button>
        </div>
        </details>
        <p id="deal-count" class="note" role="status"></p>
        <div id="deal-result">
          <label>Choose an agreement<select id="deal-select"></select></label>
          <div class="deal-panels">
            <div class="deal-info">
              <div class="label" id="deal-type"></div>
              <h3 id="deal-name"></h3>
              <p id="deal-unit"></p><p id="deal-union" class="note"></p>
              <div id="deal-dates"></div>
              <p id="deal-timing"></p>
              <p id="deal-explain" class="note"></p>
              <div class="row" id="deal-links"></div>
            </div>
            <div class="deal-pay">
              <h3>What changed in base pay?</h3>
              <p><strong id="deal-annual"></strong> average annual adjustment over the agreement</p>
              <ol id="deal-raises"></ol>
              <p class="note">The federal table lists up to three increases without their effective dates. They may fall in different years. Adding them together can misstate the raise.</p>
              <p class="note" id="deal-cola"></p>
              <div class="deal-inflation">
                <h4>What did prices do around settlement?</h4>
                <p id="deal-cpi"></p>
                <p class="note">That year can differ from the contract period. To check purchasing power, replace the sample pay and adjust the dates in Wage Window.</p>
                <p><a id="deal-wage">Check my pay in Wage Window →</a></p>
              </div>
            </div>
          </div>
          <div class="row deal-sources" id="deal-sources"></div>
        </div>
        <section id="sectors" aria-labelledby="sectors-title">
          <h3 id="sectors-title">How do agreements compare across industries?</h3>
          <p>These averages cover all major agreements settled in each year for the selected industry. Larger bargaining units carry more weight. The latest year runs through {edition}.</p>
          <div class="controls">
            <label>Industry to compare<select id="sector-select"></select></label>
            <button id="sector-follow" type="button">Use selected deal’s industry</button>
          </div>
          <div id="sector-table"></div>
          <p class="note">* Partial year. First year covers wage changes in year one. Annual covers the full agreement. <a href="{sources[TOTALS]}#H2_3">Federal industry tables ↗︎</a></p>
        </section>
      </div>
      <details class="ledger-notes">
        <summary>Sources and how we match agreements</summary>
        <p>Employment and Social Development Canada’s Labour Program publishes <a href="{sources['wages-listing-industry-month']}">monthly</a> and <a href="{sources['wages-listing-industry-quarter']}">quarterly</a> wage tables. Overlapping files count once. A base rate represents a job classification. Individual pay changes can differ.</p>
        <p>We add a contract start only when the <a href="{sources['terms']}">settlement file</a> matches the unit and dates. We show a previous expiry only when the <a href="{sources['expiry']}">expiry table</a> links the new file and the employer, union, job group, location, jurisdiction and consecutive dates agree. A missing link leaves the earlier timing unknown.</p>
        <p>Canadian price changes use Statistics Canada’s all-items Consumer Price Index, unadjusted, for the 12 months ending in the settlement month. This comparison uses the Wage Window copy of <a href="https://www150.statcan.gc.ca/t1/tbl1/en/tv.action?pid=1810000401">table 18-10-0004-01</a>.</p>
        <div class="row"><a href="{BASE}wages/technical-notes.html">Labour Program definitions</a>
        <a href="../data/settlements.json" download>Download the ledger (JSON)</a></div>
      </details>
      <noscript>Enable JavaScript to filter agreements or use the source tables above.</noscript>
      <script type="application/json" id="ledger-data">{payload}</script>
    </section>'''
    dataset = {'@type':'Dataset', '@id':base+'history/#bargaining', 'name':'Canadian bargaining ledger',
               'description':description, 'url':base+'history/#bargaining', 'dateModified':data['asOf'],
               'spatialCoverage':'Canada', 'creator':{'@type':'Organization','name':'CoolCode.ca'},
               'isBasedOn':list(sources.values()),
               'distribution':{'@type':'DataDownload','contentUrl':base+'data/settlements.json','encodingFormat':'application/json'}}
    return html, dataset
