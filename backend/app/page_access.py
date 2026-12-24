"""Parent grants include all children. Child grants never imply a parent grant."""
CHILDREN = {
    "dashboard": {"home":"Home","summary":"Summary","overview":"Overview","alerts":"Predictive Insights"},
    "report": {
        "sample":"FA Sample Report","pending-jobs":"Pending Jobs","worklist":"Worklist",
        "resampling-workload":"Resampling Workload","daily":"Daily Report","calendar":"MID Calendar",
        "tat-summary":"TAT Summary","tat":"TAT Report","supplier":"Supplier Performance",
        "ilog":"iLog","mid-lifecycle":"MID Lifecycle","mid-lifecycle-v2":"MID Lifecycle v2",
        "day-review":"Day in Review","lab-performance":"Lab Performance Report","elements":"Element Reports","self-service":"Self Service Reporting"},
    "sqi":{"documents":"Documents","workbook":"Workbook"},
    "attention":{"documents":"Documents","workbook":"Workbook"},
    "config":{"locations":"Plant","materials":"Material","suppliers":"Supplier","attributes":"Quality Attributes",
              "data":"Data Management","specs":"Quality Spec Sheet","workflow":"Workflow Configuration",
              "database":"Database Configuration","deployment":"Docker Deployment"},
    "docs":{"overview":"Overview","configuration":"Configuration Guide","logic":"Application Logic",
            "user":"User Guide","pdf-guide":"PDF Working Guide","statuses":"Quality & Workflow Status",
            "system-flow":"System Flow","api":"API Documentation","data-model":"Data Model"},
    "users":{"accounts":"Users","groups":"User Groups & Page Access"},
}

REPORTS = {"material-quality-register":"sample","supplier-performance":"supplier","mid-calendar":"calendar",
           "element-reports":"elements", **{k:k for k in ("tat","tat-summary","worklist","daily","pending-jobs",
           "day-review","resampling-workload","ilog","self-service","lab-performance")}}
CONFIG = {"plants":"locations","store-locations":"locations","sms-locations":"locations",
          "materials":"materials","suppliers":"suppliers","attribute-groups":"attributes",
          "quality-attributes":"attributes","specifications":"specs","specification-version-logs":"specs",
          "workflow":"workflow","deployment":"deployment","database":"database",
          **{k:"data" for k in ("demo-status","load-demo","load-demo-complete","load-demo-masters",
                                 "reset-app","reset-masters","superset-demo")}}


def children(parent):
    return [{"key":parent+":"+k,"label":v} for k,v in CHILDREN.get(parent,{}).items()]


def permits(pages, path, method, required):
    if not required or pages.intersection(required):
        return True
    root, _, tail = path.removeprefix("/api/v1/").partition("/")
    key = tail.split("/")[0]
    if root == "reports":
        if tail == "tat/locations":
            return any(p.startswith("report:") for p in pages)
        if key == "mid-lifecycle":
            return bool(pages & {"report:mid-lifecycle","report:mid-lifecycle-v2"})
        return key in REPORTS and "report:"+REPORTS[key] in pages
    if root == "dashboard":
        if key == "locations":
            return bool(pages & {"dashboard:summary","dashboard:home","dashboard:alerts"})
        part = "summary" if key=="summary" else "home" if key else "overview"
        return "dashboard:"+part in pages
    if root == "alerts":
        return "dashboard:alerts" in pages
    if root in ("sqi","attention"):
        return root+":workbook" in pages
    if root == "documentation":
        return "docs:data-model" in pages
    if root == "admin":
        if method == "GET" and key == "groups":
            return bool(pages & {"users:groups","users:accounts"})
        return ("users:accounts" if key in ("users","locations") else "users:groups") in pages
    if root == "config":
        if method=="GET" and key in ("materials","quality-attributes","attribute-groups") and "config:specs" in pages:
            return True
        return key in CONFIG and "config:"+CONFIG[key] in pages
    if root in ("materials","suppliers"):
        return any(p.startswith(("report:","config:")) for p in pages)
    if root == "receipts" and method=="GET" and "receipts" in required:
        return bool(pages & {"dashboard:overview","report:sample","report:supplier"})
    return False
