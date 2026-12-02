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

def measured(browser, html, candidate):
    backend=Backend()
    context,page=setup(browser,backend,html)
    tab(page,"shopping")
    expect(button(page,"shop-toggle","r-000")).to_be_visible()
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
    start_day=page.evaluate("rootWrites")
    button(page,"editrecord","r-101").click()
    page.locator('#form input[name="title"]').fill("Gallery")
    page.locator('#form button[type="submit"]').click()
    expect(page.get_by_text("Gallery",exact=True).first).to_be_visible()
    day_writes=page.evaluate("rootWrites")-start_day
    # Financial mutation with expanded breakdown.
    tab(page,"budget")
    expect(button(page,"editcost","c-001")).to_be_visible()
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
    context.close()
    return result

def main():
    with sync_playwright() as p:
        browser=p.chromium.launch(headless=True)
        a=measured(browser,BASE_HTML,False)
        b=measured(browser,CANDIDATE,True)
        browser.close()
    reduction=100*(1-b["full"]/a["full"])
    print(json.dumps({"baseline":a,"candidate":b,"reductionPercent":reduction},indent=2))
    assert a["full"]>0 and reduction>=80, "Full render reduction below acceptance target"

if __name__=="__main__":
    main()
