"""OPT-02 browser regression. Synthetic data only; all requests intercepted."""
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import urlparse, parse_qs

from playwright.sync_api import sync_playwright, expect

HERE = Path(__file__).resolve().parents[1]
BASE = "4fe855f88813384b3c3c2b6097f70f7963438ac7"
BASE_HTML = subprocess.check_output(["git", "show", f"{BASE}:travel/index.html"], text=True)
CANDIDATE = (HERE / "index.html").read_text()
USER = "11111111-1111-4111-8111-111111111111"
TRIP = "22222222-2222-4222-8222-222222222222"
URL = "http://localhost:8765/travel/index.html"
STAMP = "2026-01-01T00:00:00Z"

def record(i, kind, title, date=None, time=None, details=None):
    return dict(id=f"r-{i:03d}", trip_id=TRIP, revision=1, kind=kind, title=title,
                date=date, time=time, end_date=None, duration_minutes=30, location="Test",
                notes="", url="", status="planned", details=details or {}, updated_at=STAMP)

class Backend:
    def __init__(self):
        self.seq = 1
        self.trip = dict(id=TRIP, owner_id=USER, name="OPT-02 regression", destination="Japan",
                         currency="EUR", travellers=2, budget=1000, contingency_pct=10,
                         start_date="2026-01-01", end_date="2026-01-03", country_codes=["JP"],
                         status="planned", notes="", updated_at=STAMP, revision=1)
        self.records = [record(i, "shopping", f"Item {i:02}", details={"group": "Group A",
                        "quantity": 1, "unit_price": 2, "price_currency": "EUR", "purchased": False})
                        for i in range(24)]
        self.records.extend([record(101,"activity","Museum","2026-01-01","09:00"),
                             record(102,"activity","Lunch","2026-01-01","12:00")])
        self.costs = [dict(id="c-001", trip_id=TRIP, revision=1, title="Hotel", category="accommodation",
                           currency="EUR", fx_rate=1, estimate=100, committed=100, paid=0, payer="Tester",
                           due_date="2026-01-03", notes="", updated_at=STAMP),
                      dict(id="c-002", trip_id=TRIP, revision=1, title="Train", category="transport",
                           currency="EUR", fx_rate=1, estimate=80, committed=80, paid=0, payer="Tester",
                           due_date=None, notes="", updated_at=STAMP)]
        self.scenarios = []
        self.calls = []
        self.next_id = 200

    def change(self, row, patch):
        row.update(patch)
        row["revision"] += 1
        self.seq += 1

    def route(self, route, html):
        req = route.request
        u = urlparse(req.url)
        q = {k:v[0] for k,v in parse_qs(u.query).items()}
        headers = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "*",
                   "Access-Control-Allow-Methods": "GET, POST, PATCH, DELETE, OPTIONS"}
        def send(obj, status=200):
            route.fulfill(status=status, headers=headers, content_type="application/json",
                          body=json.dumps(obj))
        if u.hostname == "localhost":
            if u.path.endswith("index.html"):
                route.fulfill(status=200, content_type="text/html", body=html)
            elif u.path.endswith("country-flags.svg"):
                route.fulfill(status=200, content_type="image/svg+xml",
                              body=(HERE / "country-flags.svg").read_text())
            else:
                route.fulfill(status=404, body="")
            return
        if not u.path.startswith("/rest/v1/"):
            route.fulfill(status=404, headers=headers, body="")
            return
        if req.method == "OPTIONS":
            route.fulfill(status=204, headers=headers)
            return
        table = u.path.removeprefix("/rest/v1/")
        self.calls.append((table, req.method, q))
        if table == "travel_v4_sync_signals":
            return send([{"seq": self.seq}])
        if table == "rpc/travel_v4_share":
            return send([] if req.post_data_json["p_action"] == "inbox" else {"members": [], "invitations": []})
        if table == "rpc/travel_v4_checkpoint":
            return send({})
        if table == "rpc/travel_v4_apply_offline":
            op=req.post_data_json
            rows={"travel_v4_records":self.records,"travel_v4_costs":self.costs,
                  "travel_v4_scenarios":self.scenarios}[op["p_table"]]
            row=next((x for x in rows if x["id"]==op["p_record"]),None)
            if op["p_kind"]!="create" and (row is None or str(row["revision"])!=str(op["p_revision"])):
                return send({"message":"REVISION_CONFLICT"},409)
            if op["p_kind"]=="delete":
                rows.remove(row)
                self.seq+=1
                return send({"applied":True})
            if op["p_kind"]=="create":
                row=dict(id=op["p_record"],trip_id=op["p_trip"],revision=1,updated_at=STAMP,**op["p_body"])
                rows.append(row)
                self.seq+=1
            else:
                self.change(row,op["p_body"])
            return send({"applied":True,"record":row})
        rows = {"travel_v4_trips": [self.trip], "travel_v4_records": self.records,
                "travel_v4_costs": self.costs, "travel_v4_scenarios": self.scenarios}.get(table)
        if rows is None:
            return send([])
        def match(row):
            rid = q.get("id","")
            return ((not rid or
                     (rid.startswith("eq.") and row["id"] == rid[3:]) or
                     (rid.startswith("in.(") and row["id"] in rid[4:-1].split(",")) or
                     (rid.startswith("gt.") and row["id"] > rid[3:]))
                    and (not q.get("revision") or str(row["revision"]) == q["revision"][3:]))
        selected = [x for x in rows if match(x)]
        if req.method == "GET":
            selected = sorted(selected,key=lambda x:x["id"])
            if q.get("select") == "id,revision":
                selected = [{k:x[k] for k in ("id","revision")} for x in selected]
            return send(selected)
        if req.method == "PATCH":
            for row in selected:
                self.change(row, req.post_data_json)
            return send(selected)
        if req.method == "DELETE":
            for row in selected:
                rows.remove(row)
                self.seq += 1
            return send(selected)
        if req.method == "POST":
            self.next_id += 1
            obj = dict(id=f"r-{self.next_id:03d}", revision=1, updated_at=STAMP,
                       **req.post_data_json)
            rows.append(obj)
            self.seq += 1
            return send([obj])
        return send([],400)

def setup(browser, backend, html):
    context = browser.new_context(viewport={"width":393,"height":852},is_mobile=True,
                                  has_touch=True,service_workers="block")
    context.route("**/*", lambda route: backend.route(route, html))
    page = context.new_page()
    page.add_init_script("""(() => {
      sessionStorage.setItem('travel-v4-auth-session', JSON.stringify({
        access_token:'synthetic',refresh_token:'synthetic',expires_at:Math.floor(Date.now()/1000)+3600,
        user:{id:'11111111-1111-4111-8111-111111111111',email:'fixture@example.invalid'}}));
      window.rootWrites=0; const d=Object.getOwnPropertyDescriptor(Element.prototype,'innerHTML');
      Object.defineProperty(Element.prototype,'innerHTML',{...d,set(v){if(this.id==='root')rootWrites++;d.set.call(this,v)}});
      window.fakeSockets=[];
      window.WebSocket=class {
        constructor(){this.readyState=0;fakeSockets.push(this);setTimeout(()=>{this.readyState=1;this.onopen?.()},0)}
        send(raw){const m=JSON.parse(raw);if(m.event==='phx_join'){this.topic=m.topic;
          setTimeout(()=>this.onmessage?.({data:JSON.stringify({event:'phx_reply',ref:'join',payload:{status:'ok'}})}),0)}
          if(m.event==='heartbeat')this.onmessage?.({data:JSON.stringify({event:'phx_reply',ref:m.ref})})}
        close(){this.readyState=3}
      };
      window.emitSync=()=>fakeSockets.filter(s=>s.readyState===1&&s.topic).forEach(s=>s.onmessage?.({
        data:JSON.stringify({event:'postgres_changes',topic:s.topic})}));
    })()""")
    page.goto(URL)
    expect(page.locator("button[data-action=open]").first).to_be_visible(timeout=15000)
    page.wait_for_timeout(450)
    page.locator("button[data-action=open]").first.click()
    expect(page.locator("nav.tc-nav")).to_be_visible(timeout=15000)
    page.wait_for_timeout(450)
    return context,page

def tab(page,name):
    page.locator(f'nav [data-id="{name}"]').click()

def button(page,action,rid):
    return page.locator(f'button[data-action="{action}"][data-id="{rid}"]')

def layout(page):
    return page.evaluate("""() => [...document.querySelectorAll('#root .section,#root .card,#root .listrow,#root .costline,#root .tc-nav,#root .hero,#root .tc-budgethero')].map(e=>{
        const r=e.getBoundingClientRect(),s=getComputedStyle(e);
        return [e.tagName,e.className,Math.round(r.x*10),Math.round((r.y+scrollY)*10),
                Math.round(r.width*10),Math.round(r.height*10),s.fontSize,s.backgroundColor,s.color];
    })""")

def measured(browser, html, candidate):
    backend=Backend()
    context,page=setup(browser,backend,html)
    tab(page,"shopping")
    expect(button(page,"shop-toggle","r-000")).to_be_visible()
    layouts={"shopping":layout(page)}
    if candidate:
        page.evaluate("""() => {travelRenderDiagnostics.reset();window.savedRow=document.querySelector('[data-opt-key="shop:r-023"]');
           window.savedNav=document.querySelector('nav.tc-nav');}""")
    start=page.evaluate("rootWrites")
    for i in range(20):
        rid=f"r-{i:03d}"
        button(page,"shop-toggle",rid).click()
        expect(button(page,"shop-toggle",rid)).to_have_text("Mark not purchased")
    if candidate:
        assert page.evaluate("""() => savedRow===document.querySelector('[data-opt-key="shop:r-023"]') &&
             savedNav===document.querySelector('nav.tc-nav')""")
    # A genuine incoming sequence notification, followed by delta retrieval.
    backend.change(backend.records[22],{"details":{**backend.records[22]["details"],"purchased":True}})
    page.evaluate("emitSync()")
    expect(button(page,"shop-toggle","r-022")).to_have_text("Mark not purchased",timeout=12000)
    shopping_writes=page.evaluate("rootWrites")-start
    # Open a stale editor, receive a cloud change, and attempt a conflicting save.
    button(page,"editrecord","r-023").click()
    expect(page.locator("#dialog")).to_be_visible()
    page.locator('#form input[name="title"]').fill("Unsaved draft")
    backend.change(backend.records[23],{"title":"Remote title"})
    page.evaluate("emitSync()")
    page.wait_for_timeout(450)
    assert page.locator('#form input[name="title"]').input_value()=="Unsaved draft"
    page.locator('#form button[type="submit"]').click()
    expect(page.locator("#formError")).to_contain_text("Record edited on another device")
    expect(page.locator("#dialog")).to_be_visible()
    page.locator("#cancelButton").click()
    expect(page.locator("#dialog")).not_to_be_visible()
    expect(page.get_by_text("Remote title",exact=True)).to_be_visible(timeout=12000)
    # Itinerary update on the current day.
    tab(page,"days")
    button(page,"dayopen","2026-01-01").click()
    expect(button(page,"editrecord","r-101")).to_be_visible()
    layouts["itinerary"]=layout(page)
    start_day=page.evaluate("rootWrites")
    button(page,"editrecord","r-101").click()
    page.locator('#form input[name="title"]').fill("Gallery")
    page.locator('#form button[type="submit"]').click()
    expect(page.get_by_text("Gallery",exact=True).first).to_be_visible()
    day_writes=page.evaluate("rootWrites")-start_day
    # Financial mutation with expanded breakdown.
    tab(page,"budget")
    expect(button(page,"editcost","c-001")).to_be_visible()
    layouts["budget"]=layout(page)
    page.locator("details.card summary").first.click()
    start_cost=page.evaluate("rootWrites")
    button(page,"editcost","c-001").click()
    page.locator('#form input[name="estimate"]').fill("200")
    page.locator('#form button[type="submit"]').click()
    expect(page.locator(".tc-total")).to_contain_text("308.00")
    cost_writes=page.evaluate("rootWrites")-start_cost
    if candidate:
        assert page.locator("details.card").first.evaluate("(el)=>el.open")
        metrics=page.evaluate("travelRenderDiagnostics.snapshot()")
        assert metrics["fallbackRenders"]==0
        assert metrics["eligibleFullRenders"]==0
    else:
        metrics={}
    result={"shopping":shopping_writes,"itinerary":day_writes,"finance":cost_writes,
            "full":shopping_writes+day_writes+cost_writes,"diagnostics":metrics}
    result["layout"]=layouts
    context.close()
    return result

def offline_regression(browser):
    backend=Backend()
    ca,a=setup(browser,backend,CANDIDATE)
    cb,b=setup(browser,backend,CANDIDATE)
    tab(a,"shopping")
    tab(b,"shopping")
    a.get_by_role("button",name="Set up PIN",exact=True).first.click()
    expect(a.locator("#dialog")).to_be_visible()
    a.locator('#form input[name="pin"]').fill("583917")
    a.locator('#form input[name="confirmPin"]').fill("583917")
    a.locator('#form button[type="submit"]').click()
    expect(a.locator("#dialog")).not_to_be_visible(timeout=15000)
    assert a.evaluate("!!localStorage.getItem('travel-v41-pin-vault')")
    a.evaluate("travelRenderDiagnostics.reset()")
    b.evaluate("travelRenderDiagnostics.reset()")
    ca.set_offline(True)
    expect(a.locator("#liveSyncStatus")).to_have_text("Offline")
    button(a,"shop-toggle","r-000").click()
    expect(button(a,"shop-toggle","r-000")).to_have_text("Mark not purchased")
    assert not backend.records[0]["details"]["purchased"]
    expect(button(b,"shop-toggle","r-000")).to_have_text("Mark purchased")
    button(b,"shop-toggle","r-001").click()
    expect(button(b,"shop-toggle","r-001")).to_have_text("Mark not purchased")
    ca.set_offline(False)
    expect(button(a,"shop-toggle","r-001")).to_have_text("Mark not purchased",timeout=20000)
    assert backend.records[0]["details"]["purchased"]
    b.evaluate("emitSync()")
    expect(button(b,"shop-toggle","r-000")).to_have_text("Mark not purchased",timeout=15000)
    # A same-sequence notification must not reconstruct the interface.
    expect(a.locator("#liveSyncStatus")).to_have_text("Live sync connected",timeout=30000)
    before=a.evaluate("travelRenderDiagnostics.snapshot().skippedSyncChecks")
    a.evaluate("emitSync()")
    a.wait_for_function("(n)=>travelRenderDiagnostics.snapshot().skippedSyncChecks>n",arg=before,timeout=15000)
    # Conflicting offline edits are preserved for review, not silently applied.
    ca.set_offline(True)
    expect(a.locator("#liveSyncStatus")).to_have_text("Offline")
    button(a,"shop-toggle","r-002").click()
    expect(button(a,"shop-toggle","r-002")).to_have_text("Mark not purchased")
    button(b,"editrecord","r-002").click()
    b.locator('#form input[name="title"]').fill("Remote item")
    b.locator('#form button[type="submit"]').click()
    expect(b.get_by_text("Remote item",exact=True)).to_be_visible()
    ca.set_offline(False)
    expect(a.get_by_text("Conflict: review before continuing",exact=True)).to_be_visible(timeout=20000)
    expect(a.get_by_text("Remote item",exact=True)).to_be_visible()
    assert not backend.records[2]["details"]["purchased"]
    assert backend.records[2]["title"]=="Remote item"
    expect(button(a,"shop-toggle","r-002")).to_have_text("Mark purchased")
    am=a.evaluate("travelRenderDiagnostics.snapshot()")
    bm=b.evaluate("travelRenderDiagnostics.snapshot()")
    assert am["eligibleFullRenders"]==bm["eligibleFullRenders"]==0
    assert am["fallbackRenders"]==bm["fallbackRenders"]==0
    ca.close()
    cb.close()
    return {"offline_local_overlay":True,"reconnect_two_clients":True,
            "offline_revision_conflict":True,"unchanged_sync_skipped":True,
            "unnecessary_full_renders":0,"fallbacks":0}

def main():
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        a=measured(browser,BASE_HTML,False)
        b=measured(browser,CANDIDATE,True)
        offline=offline_regression(browser)
        browser.close()
    assert a.pop("layout")==b.pop("layout"), "Visible component layout or style changed"
    reduction=100*(1-b["full"]/a["full"])
    print(json.dumps({"baseline":a,"candidate":b,"reductionPercent":reduction,"offline":offline,"layoutParity":True},indent=2))
    assert a["full"]>0 and reduction>=80, "Full render reduction below acceptance target"

if __name__=="__main__":
    main()
