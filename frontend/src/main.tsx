import {useAnalysisReport, AnalysisScope, ReferenceGrid} from './AnalysisReport';
import {BatchPlot,BaselineNote,ConstructionNote} from './BatchPlot';
import {DateUser} from './DateBasis';
import LocationTreeFilter,{type Location} from './LocationTreeFilter';
import useLocationSelection from './useLocationSelection';
const DataModelGraph = React.lazy(() => import('./DataModelGraph'));
import FilterableTable,{GridHeaderFilterContext,headerFilteredIndices,HeaderFilters} from './FilterableTable';
import WorkflowStatusDocumentation,{WorkingGuideDownload,UpdatedWorkflowGuide} from "./WorkflowStatusDocumentation";
import SystemFlowDocumentation from "./SystemFlowDocumentation";
import DeviationAcceptance from './DeviationAcceptance';
const DeploymentTopology = React.lazy(() => import('./DeploymentTopology'));
import SpecificationExcel from './SpecificationExcel';
import ElementInsight from './ElementInsight';
import LoginJourney from './LoginJourney';
const Summary = React.lazy(() => import("./Summary"));
import ExecutiveHome from "./ExecutiveHome";
import PopupBrand from "./PopupBrand";
import React, { useEffect, useState } from "react";
import qrcode from "qrcode-generator";
import { createRoot } from "react-dom/client";
import "./style.css";
const SupplierQualityIntelligence = React.lazy(() => import("./SupplierQualityIntelligence"));
const SqiDocuments = React.lazy(() => import("./SqiDocuments"));
import AttentionSeverityHelp from "./AttentionSeverityHelp";
const AttentionDocuments = React.lazy(() => import("./AttentionDocuments"));
import SupersetDemo from "./SupersetDemo";
const AlertsDashboard = React.lazy(() => import("./AlertsDashboard"));
import LaboratoryWorkbench from "./LaboratoryWorkbench";
import ReadingControls from "./ReadingControls";
import SidebarIcon from "./SidebarIcon";
import PageBreadcrumb,{BreadcrumbItem} from "./PageBreadcrumb";
import SelfServiceReporting, {openSuperset} from "./SelfServiceReporting";
const ILog = React.lazy(() => import("./ILog"));
const TatReport = React.lazy(() => import("./TatReport"));
const MidCalendarReport = React.lazy(() => import("./MidCalendarReport"));
const DailyReport = React.lazy(() => import("./DailyReport"));
const WorklistReport = React.lazy(() => import("./WorklistReport"));
const ResamplingWorkload = React.lazy(() => import("./ResamplingWorkload"));
const ElementReports = React.lazy(() => import("./ElementReports"));
const TatSummaryReport = React.lazy(() => import("./TatSummaryReport"));
import {useReportScope} from "./ReportScope";
import DatabaseConfiguration from "./DatabaseConfiguration";
const WorkflowConfiguration = React.lazy(() => import("./WorkflowConfiguration"));
import "./compact-theme.css";
import "./analysis-workspace.css";
import "./clean-headers.css";
import "./apple-theme.css";
import "./app-themes.css";
import "./lims-design.css";
import "./grid-headers.css";
import "./appearance";

const gridCollator = new Intl.Collator(undefined, { numeric: true });
const API = import.meta.env.VITE_API_BASE_URL || "http://localhost:8000/api/v1";
const API_ROOT = API.replace(/\/api\/v1\/?$/, "");
const apiFetch = (input: RequestInfo | URL, init: RequestInit = {}) => {
  const token = localStorage.getItem("faiqm_token");
  return window.fetch(input, { ...init, headers: { ...init.headers, ...(token ? { Authorization: `Bearer ${token}` } : {}) } });
};
type AnyObj = Record<string, any>;
const localDateTime = () => {
  const d = new Date();
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 16);
};
const today = () => localDateTime().slice(0, 10);
function Badge({ children }: { children: React.ReactNode }) {
  const status =
    typeof children === "string" || typeof children === "number"
      ? String(children).trim().toUpperCase()
      : Array.isArray(children) &&
          children.every((child) => typeof child === "string" || typeof child === "number")
        ? children.join("").trim().toUpperCase()
        : undefined;
  return (
    <span className="badge" data-status={status}>
      {children}
    </span>
  );
}
type GridSort = [string, (row: any) => any];
function DataGrid({
  rows,
  searchText,
  sortOptions,
  children,
  initialPageSize = 10,
  initialDirection = "asc",
  initialSort = 0,
  exportName = "grid-data",
  onSearchChange,
}: {
  rows: any[];
  searchText: (row: any) => string;
  sortOptions: GridSort[];
  children: (pageRows: any[]) => React.ReactNode;
  initialPageSize?: number;
  initialDirection?: "asc" | "desc";
  initialSort?: number;
  exportName?: string;
  onSearchChange?: (query:string)=>void;
}) {
  const [headerFilters,setHeaderFilters]=useState<HeaderFilters>({});
  const [query, setQuery] = useState(""),
    [columnFilters, setColumnFilters] = useState<Record<string, string>>({}),
    [sortKey, setSortKey] = useState(String(initialSort)),
    [direction, setDirection] = useState<string>(initialDirection),
    [pageSize, setPageSize] = useState(initialPageSize),
    [page, setPage] = useState(1);
  const headerIndices=Object.values(headerFilters).some(Boolean)?headerFilteredIndices(children(rows),headerFilters):null;
  const headerMatches=headerIndices===null?null:new Set(headerIndices);
  const needle = query.trim().toLowerCase();
  const activeFilters = sortOptions.map(([,getter], index) => ({
    getter, value: (columnFilters[index] || "").trim().toLowerCase()
  })).filter(item => item.value);
  const filtered = rows.filter((row,rowIndex) => {
    if(headerMatches&&!headerMatches.has(rowIndex))return false;
    if (needle && !searchText(row).toLowerCase().includes(needle)) return false;
    return activeFilters.every(({getter,value}) => String(getter(row) ?? "").toLowerCase().includes(value));
  });
  const getter = sortOptions[Number(sortKey)]?.[1] || (() => "");
  const sorted = [...filtered].sort((left, right) => {
    const a = getter(left),
      b = getter(right);
    const comparison =
      typeof a === "number" && typeof b === "number"
        ? a - b
        : gridCollator.compare(String(a ?? ""), String(b ?? ""));
    return direction === "asc" ? comparison : -comparison;
  });
  const pageCount = Math.max(1, Math.ceil(sorted.length / pageSize));
  const safePage = Math.min(page, pageCount);
  const pageRows = sorted.slice((safePage - 1) * pageSize, safePage * pageSize);
  useEffect(() => setPage(1), [query, columnFilters, headerFilters, sortKey, direction, pageSize, rows.length]);
  const downloadCsv = () => {
    const csvCell = (value: any) => `"${String(value ?? "").replace(/"/g, '""')}"`;
    const csv = [
      sortOptions.map(([label]) => csvCell(label)).join(","),
      ...sorted.map((row) => sortOptions.map(([, getValue]) => csvCell(getValue(row))).join(",")),
    ].join("\r\n");
    const blob = new Blob(["\ufeff", csv], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `${exportName}-${today()}.csv`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  };
  return (
    <div className="dataGrid">
      <div className="dataGridToolbar">
        <label>
          Filter
          <input
            value={query}
            placeholder="Filter rows…"
            onChange={(event) => {setQuery(event.target.value);onSearchChange?.(event.target.value)}}
          />
        </label>
        <label>
          Sort by
          <select value={sortKey} onChange={(event) => setSortKey(event.target.value)}>
            {sortOptions.map(([label], index) => (
              <option value={index} key={label}>{label}</option>
            ))}
          </select>
        </label>
        <label>
          Direction
          <select value={direction} onChange={(event) => setDirection(event.target.value)}>
            <option value="asc">Ascending</option>
            <option value="desc">Descending</option>
          </select>
        </label>
        <label>
          Rows
          <select value={pageSize} onChange={(event) => setPageSize(Number(event.target.value))}>
            {[10, 25, 50, 100].map((size) => <option key={size}>{size}</option>)}
          </select>
        </label>
        <button className="dataGridExport" type="button" onClick={downloadCsv} disabled={!sorted.length}>
          Download CSV
        </button>
        <span className="dataGridCount">{filtered.length.toLocaleString()} row{filtered.length === 1 ? "" : "s"}</span>
      </div>
      <div className="dataGridColumnFilters" aria-label="Column filters">
        {sortOptions.map(([label], index) => (
          <label key={label}>
            {label}
            <input
              value={columnFilters[index] || ""}
              placeholder={`Filter ${label.toLowerCase()}…`}
              onChange={(event) => setColumnFilters({ ...columnFilters, [index]: event.target.value })}
            />
          </label>
        ))}
        {Object.values(columnFilters).some((value) => value) && (
          <button type="button" onClick={() => setColumnFilters({})}>Clear column filters</button>
        )}
      </div>
      <GridHeaderFilterContext.Provider value={{filters:headerFilters,change:setHeaderFilters}}>{children(pageRows)}</GridHeaderFilterContext.Provider>
      <div className="dataGridPager">
        <button type="button" disabled={safePage === 1} onClick={() => setPage(1)}>First</button>
        <button type="button" disabled={safePage === 1} onClick={() => setPage(safePage - 1)}>Previous</button>
        <span>Page <b>{safePage}</b> of <b>{pageCount}</b></span>
        <button type="button" disabled={safePage === pageCount} onClick={() => setPage(safePage + 1)}>Next</button>
        <button type="button" disabled={safePage === pageCount} onClick={() => setPage(pageCount)}>Last</button>
      </div>
    </div>
  );
}
function LoginPage({ onLogin }: { onLogin: (user: any) => void }) {
  const [username,setUsername]=useState(""),[password,setPassword]=useState(""),[error,setError]=useState(""),[busy,setBusy]=useState(false);
  const submit=async(event:any)=>{event.preventDefault();setBusy(true);setError("");try{const response=await apiFetch(API+"/auth/login",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({username,password})});const body=await response.json();if(!response.ok)throw new Error(body.detail||"Unable to sign in");localStorage.setItem("faiqm_token",body.token);onLogin(body.user);}catch(reason){setError(reason instanceof Error?reason.message:"Unable to sign in");}finally{setBusy(false)}};
  return <div className="loginPage"><div className="loginVisual"><div className="loginBrand"><img src="/jsw-group-logo.webp" alt="JSW Group"/><span>FA-IQM</span></div><div><span className="eyebrow">FERRO ALLOY STORE</span><h1 className="loginProductTitle">Incoming Ferro Alloy<br/>Quality Management<span>and Predictive Insights</span></h1><p>Controlled receipts, laboratory quality, specifications and supplier insights in one secure workspace.</p><LoginJourney/></div><footer className="loginCredits"><small>Integrated Steel Plant · Quality Assurance</small><strong>Developed by VJNR MoM Team</strong><span>Credits: Niveditha, Bhuvana, Abhishek, SMS MES team</span></footer></div><form className="loginCard" onSubmit={submit}><span className="eyebrow">FAIQMS</span><h2>Welcome back</h2><p>Sign in with your FA-IQM credentials.</p>{error&&<div className="loginError">{error}</div>}<label>Username<input autoFocus autoComplete="username" value={username} onChange={event=>setUsername(event.target.value)} required/></label><label>Password<input type="password" autoComplete="current-password" value={password} onChange={event=>setPassword(event.target.value)} required/></label><button className="primary" disabled={busy}>{busy?"Signing in…":"Sign In"}</button></form></div>;
}

function ManagedUserRow({ user, groups, refresh, notify }: any) {
  const [form,setForm]=useState({display_name:user.display_name,group_id:user.group_id,active:user.active,password:""});
  const save=async()=>{const response=await apiFetch(API+`/admin/users/${user.id}`,{method:"PUT",headers:{"Content-Type":"application/json"},body:JSON.stringify(form)});const body=await response.json();notify(response.ok?"User updated.":body.detail);if(response.ok){setForm({...form,password:""});refresh();}};
  const remove=async()=>{if(!confirm(`Delete user ${user.username}?`))return;const response=await apiFetch(API+`/admin/users/${user.id}`,{method:"DELETE"});const body=await response.json();notify(response.ok?"User deleted.":body.detail);if(response.ok)refresh();};
  return <tr><td><b>{user.username}</b>{user.is_master&&<><br/><small>MASTER USER</small></>}</td><td><input value={form.display_name} onChange={event=>setForm({...form,display_name:event.target.value})}/></td><td><select disabled={user.is_master} value={form.group_id} onChange={event=>setForm({...form,group_id:event.target.value})}>{groups.map((group:any)=><option key={group.id} value={group.id}>{group.group_name}</option>)}</select></td><td><input autoComplete="new-password" placeholder="New password (optional)" type="password" value={form.password} onChange={event=>setForm({...form,password:event.target.value})}/></td><td><label className="check"><input disabled={user.is_master} type="checkbox" checked={form.active} onChange={event=>setForm({...form,active:event.target.checked})}/> Active</label></td><td><div className="rowActions"><button onClick={save}>Save</button><button className="danger" disabled={user.is_master} onClick={remove}>Delete</button></div></td></tr>;
}

function UserManagement({ notify }: any) {
  const [area,setArea]=useState("USERS"),[users,setUsers]=useState<any[]>([]),[groups,setGroups]=useState<any[]>([]),[pages,setPages]=useState<any[]>([]),
    [userForm,setUserForm]=useState({username:"",display_name:"",password:"",group_id:""}),[groupForm,setGroupForm]=useState<any>({id:"",group_name:"",pages:[]});
  const load=async()=>{const [userRows,groupRows,pageRows]=await Promise.all([apiFetch(API+"/admin/users").then(r=>r.json()),apiFetch(API+"/admin/groups").then(r=>r.json()),apiFetch(API+"/admin/pages").then(r=>r.json())]);setUsers(userRows);setGroups(groupRows);setPages(pageRows);setUserForm(current=>({...current,group_id:current.group_id||groupRows[0]?.id||""}));};
  useEffect(()=>{load()},[]);
  const addUser=async(event:any)=>{event.preventDefault();const response=await apiFetch(API+"/admin/users",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(userForm)});const body=await response.json();notify(response.ok?"User created.":body.detail);if(response.ok){setUserForm({username:"",display_name:"",password:"",group_id:groups[0]?.id||""});load();}};
  const saveGroup=async(event:any)=>{event.preventDefault();const response=await apiFetch(API+(groupForm.id?`/admin/groups/${groupForm.id}`:"/admin/groups"),{method:groupForm.id?"PUT":"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(groupForm)});const body=await response.json();notify(response.ok?`User group ${groupForm.id?"updated":"created"}.`:body.detail);if(response.ok){setGroupForm({id:"",group_name:"",pages:[]});load();}};
  const editGroup=(group:any)=>setGroupForm({id:group.id,group_name:group.group_name,pages:[...group.pages]});
  const deleteGroup=async(group:any)=>{if(!confirm(`Delete group ${group.group_name}?`))return;const response=await apiFetch(API+`/admin/groups/${group.id}`,{method:"DELETE"});const body=await response.json();notify(response.ok?"User group deleted.":body.detail);if(response.ok)load();};
  return <><div className="configTabs"><button className={area==="USERS"?"active":""} onClick={()=>setArea("USERS")}>Users</button><button className={area==="GROUPS"?"active":""} onClick={()=>setArea("GROUPS")}>User Groups & Page Access</button></div>
    {area==="USERS"?<><section className="panel"><div className="panelTitle"><div><h2>Add User</h2><p className="muted">Create credentials and assign the user to an access group.</p></div></div><form className="userCreateForm" autoComplete="off" onSubmit={addUser}><label>Username<input autoComplete="off" value={userForm.username} onChange={event=>setUserForm({...userForm,username:event.target.value})} required/></label><label>Display Name<input autoComplete="off" value={userForm.display_name} onChange={event=>setUserForm({...userForm,display_name:event.target.value})} required/></label><label>Initial Password<input autoComplete="new-password" type="password" minLength={8} value={userForm.password} onChange={event=>setUserForm({...userForm,password:event.target.value})} required/></label><label>User Group<select value={userForm.group_id} onChange={event=>setUserForm({...userForm,group_id:event.target.value})} required>{groups.map(group=><option key={group.id} value={group.id}>{group.group_name}</option>)}</select></label><button className="primary">Add User</button></form></section><section className="panel"><h2>Users & Credentials</h2><div className="tablewrap"><FilterableTable className="userTable"><thead><tr><th>Username</th><th>Display Name</th><th>User Group</th><th>Reset Password</th><th>Status</th><th>Actions</th></tr></thead><tbody>{users.map(user=><ManagedUserRow key={user.id} user={user} groups={groups} refresh={load} notify={notify}/>)}</tbody></FilterableTable></div></section></>:<><section className="panel"><div className="panelTitle"><div><h2>{groupForm.id?"Edit User Group":"Add User Group"}</h2><p className="muted">Select every application page members of this group may access.</p></div>{groupForm.id&&<button onClick={()=>setGroupForm({id:"",group_name:"",pages:[]})}>Cancel Edit</button>}</div><form onSubmit={saveGroup}><label className="groupNameField">Group Name<input value={groupForm.group_name} onChange={event=>setGroupForm({...groupForm,group_name:event.target.value})} required/></label><div className="pagePermissionGrid">{pages.map(page=><label className="check" key={page.key}><input type="checkbox" checked={groupForm.pages.includes(page.key)} onChange={event=>setGroupForm({...groupForm,pages:event.target.checked?[...groupForm.pages,page.key]:groupForm.pages.filter((key:string)=>key!==page.key)})}/>{page.label}</label>)}</div><div className="actions"><button className="primary">{groupForm.id?"Save Group":"Add Group"}</button></div></form></section><section className="panel"><h2>Configured User Groups</h2><DataGrid rows={groups} searchText={group=>`${group.group_name} ${group.pages.join(" ")}`} sortOptions={[["Group",group=>group.group_name],["Users",group=>group.user_count]]}>{gridRows=><div className="tablewrap"><FilterableTable><thead><tr><th>Group</th><th>Accessible Pages</th><th>Users</th><th>Actions</th></tr></thead><tbody>{gridRows.map(group=><tr key={group.id}><td><b>{group.group_name}</b>{group.is_system&&<><br/><small>SYSTEM GROUP</small></>}</td><td><div className="permissionBadges">{group.pages.map((key:string)=><Badge key={key}>{pages.find(page=>page.key===key)?.label||key}</Badge>)}</div></td><td>{group.user_count}</td><td><div className="rowActions"><button onClick={()=>editGroup(group)}>Edit</button><button className="danger" disabled={group.is_system||group.user_count>0} onClick={()=>deleteGroup(group)}>Delete</button></div></td></tr>)}</tbody></FilterableTable></div>}</DataGrid></section></>}
  </>;
}

function App() {
  const [openAlertBaseline,setOpenAlertBaseline]=useState(false);
  const [reportSection,setReportSection]=useState("sample");
  const [selfServiceError,setSelfServiceError]=useState("");
  const [overviewFilter,setOverviewFilter]=useState("total");
  const overviewCategories:Record<string,string>={"Total Receipts":"total","Pending Sampling":"pending_sampling","Lab Pending":"lab_pending","Quality Review":"under_review","On Hold":"on_hold","Released":"released","Rejected":"rejected"};
  const [attentionSection, setAttentionSection] = useState<"documents" | "workbook">("workbook");
  const [sqiSection, setSqiSection] = useState<"documents" | "workbook">("workbook");
  const [authUser,setAuthUser]=useState<any>(null),[authChecking,setAuthChecking]=useState(true),
    [tab, setTab] = useState("home"),
    [dash, setDash] = useState<AnyObj>({}),
    [receipts, setReceipts] = useState<any[]>([]),
    [blockedReceipts, setBlockedReceipts] = useState<any[]>([]),
    [materials, setMaterials] = useState<any[]>([]),
    [suppliers, setSuppliers] = useState<any[]>([]),
    [plants, setPlants] = useState<any[]>([]),
    [smsLocations, setSmsLocations] = useState<any[]>([]),
    [stores, setStores] = useState<any[]>([]),
    [selected, setSelected] = useState<any>(null),
    [tests, setTests] = useState<any[]>([]),
    [msg, setMsg] = useState("");
  const [form, setForm] = useState<any>({
    plant_id: "",
    sms_id: "",
    store_id: "",
    material_id: "",
    supplier_id: "",
    supplier_batch_no: "",
    internal_batch_no: "",
    po_no: "",
    grn_no: "",
    quantity: 20,
    uom: "MT",
    vehicle_no: "",
    receipt_datetime: localDateTime(),
  });
  const [identityCheck,setIdentityCheck]=useState<any>(null),[identityError,setIdentityError]=useState(""),[receiptBusy,setReceiptBusy]=useState(false);
  const [batchHint,setBatchHint]=useState("");
  useEffect(()=>{
    if(tab!=="new" || form.resample_of_id || form.auto_internal_batch===false || form.internal_batch_no)return;
    let active=true;
    setBatchHint("Suggesting a batch number…");
    apiFetch(API+"/receipts/internal-batch-suggestion",{cache:"no-store"})
      .then(response=>{if(!response.ok)throw Error();return response.json()})
      .then(({internal_batch_no})=>{
        if(!active)return;
        setForm((current:any)=>current.internal_batch_no || current.resample_of_id || current.auto_internal_batch===false
          ? current : {...current,internal_batch_no,auto_internal_batch:true});
        setBatchHint("");
      })
      .catch(()=>{if(active)setBatchHint("Suggestion unavailable. Enter a batch number manually.")});
    return ()=>{active=false};
  },[tab,form.resample_of_id,form.internal_batch_no,form.auto_internal_batch]);
  const identityFields=["plant_id","sms_id","store_id","material_id","supplier_id","supplier_batch_no","internal_batch_no","po_no","grn_no","vehicle_no"];
  const identityKey=JSON.stringify(identityFields.map(k=>form[k]||""));
  useEffect(()=>{
    setIdentityCheck(null);setIdentityError("");
    if(tab!=="new"||!identityFields.slice(0,8).every(k=>String(form[k]||"").trim()))return;
    let cancelled=false;
    const timer=setTimeout(async()=>{try{
      const response=await apiFetch(API+"/receipts/identity-check",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(form)});
      const body=await response.json();if(!response.ok)throw new Error(body.detail||"Identity check failed");
      if(!cancelled)setIdentityCheck({...body,key:identityKey});
    }catch(e){if(!cancelled)setIdentityError(e instanceof Error?e.message:"Identity check failed");}},250);
    return()=>{cancelled=true;clearTimeout(timer)};
  },[tab,identityKey,form.resample_of_id]);
  const beginResampling=async(id:string)=>{
    try{const response=await apiFetch(API+`/receipts/${id}/resample-form`);const body=await response.json();if(!response.ok)throw new Error(body.detail||"Unable to load receipt");
      setForm({...body,grn_no:body.grn_no||"",vehicle_no:body.vehicle_no||"",receipt_datetime:localDateTime()});setIdentityCheck(null);setTab("new");setMsg("");
    }catch(e){setMsg(e instanceof Error?e.message:"Unable to load receipt")}
  };
  const get = async (path: string) => {
const r = await apiFetch(API + path);
    return r.json();
  };
  // Only fetch the active workspace. Never reuse receipt data across sessions.
  const [loadedPage,setLoadedPage] = useState("");
  const [pageError,setPageError] = useState(false);
  const [retryPage,setRetryPage] = useState(0);
  const needsData = ["dashboard","receipts","new","analysis","report"].includes(tab);
  const pageKey = authUser && needsData ? JSON.stringify([authUser.id, tab, retryPage]) : "";
  useEffect(() => {
    setLoadedPage("");
    setPageError(false);
    if (!pageKey) return;
    const controller = new AbortController();
    const {signal} = controller;
    const read = async (path:string, save:(data:any)=>void) => {
      const response = await apiFetch(API + path, {signal});
      if (!response.ok) throw Error(path);
      const data = await response.json();
      if (!signal.aborted) save(data);
    };
    const requests = [];
    if (tab === "dashboard") requests.push(read("/dashboard",setDash));
    if (tab === "dashboard" || tab === "receipts") requests.push(read("/receipts",setReceipts));
    if (tab === "receipts") requests.push(read("/receipts?release_state=BLOCKED&limit=5000",setBlockedReceipts));
    if (["new","analysis","report"].includes(tab)) {
      requests.push(read("/materials",setMaterials),read("/suppliers",setSuppliers));
    }
    if (tab === "new") requests.push(read("/config/plants",setPlants),
      read("/config/sms-locations",setSmsLocations),read("/config/store-locations",setStores));
    Promise.all(requests).then(() => {
      if (!signal.aborted) setLoadedPage(pageKey);
    }).catch(() => { if (!signal.aborted) setPageError(true); });
    return () => controller.abort();
  },[pageKey,tab]);
  useEffect(()=>{const token=localStorage.getItem("faiqm_token");if(!token){setAuthChecking(false);return;}apiFetch(API+"/auth/me").then(async response=>{if(!response.ok)throw new Error();setAuthUser(await response.json());}).catch(()=>localStorage.removeItem("faiqm_token")).finally(()=>setAuthChecking(false));},[]);
  useEffect(()=>{if(authUser&&!authUser.pages?.includes(tab)&&!(tab==="detail"&&authUser.pages?.includes("receipts"))&& !(["home","summary","alerts"].includes(tab)&&authUser.pages?.includes("dashboard")))setTab(authUser.pages?.[0]||"")},[authUser,tab]);
  const logout=async()=>{await apiFetch(API+"/auth/logout",{method:"POST"}).catch(()=>null);localStorage.removeItem("faiqm_token");setAuthUser(null);setTab("home")};
  const createReceipt = async (e: any) => {
    e.preventDefault();
    if(receiptBusy)return;
    setReceiptBusy(true);
    try {
const r = await apiFetch(API + "/receipts", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(form),
    });
    if (!r.ok) {
      const d = await r
        .json()
        .catch(() => ({ detail: "Unable to create receipt" }));
      setMsg(d.detail || "Unable to create receipt");
      return;
    }
    const created=await r.json();
    setMsg(created.resample_sequence>0?`Resampling record created (sequence ${created.resample_sequence}). Continue the sampling workflow.`:"Receipt created with the quality specification effective on the receipt date.");
    if(form.auto_internal_batch && created.internal_batch_no!==form.internal_batch_no)
      setMsg("Receipt created. The suggestion was already in use, so the assigned internal batch is "+created.internal_batch_no+".");
    setForm({...form,resample_of_id:undefined,internal_batch_no:"",auto_internal_batch:undefined});
    if(created.resample_sequence>0&&authUser.pages?.includes("receipts"))await openReceipt(created.id);else setTab("receipts");
    }catch(e){setMsg(e instanceof Error?e.message:"Unable to create receipt")}finally{setReceiptBusy(false)}
  };
  const openReceipt = async (id: string) => {
    setSelected(await get("/receipts/" + id));
    setTests([]);
    setTab("detail");
  };
  const act = async (url: string, method = "POST", body?: any) => {
const r = await apiFetch(API + url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: body ? JSON.stringify(body) : undefined,
    });
    const d = await r.json();
    if (!r.ok) {
      setMsg(d.detail || "Action failed");
      return null;
    }
    setMsg("Action completed.");
    if (selected) openReceipt(selected.id);
    return d;
  };
  const openTests = async (s: any) =>
    setTests(await get("/samples/" + s.id + "/required-tests"));
  const saveTests = async (sid: string) => {
    const saved=await act(
      "/samples/" + sid + "/results",
      "PUT",
      tests.map((t) => ({
        specification_attribute_id: t.specification_attribute_id,
        numeric_result:
          t.data_type === "NUMERIC" && t.result !== ""
            ? Number(t.result)
            : null,
        text_result: t.data_type !== "NUMERIC" ? t.result || null : null,
      })),
    );
    if(saved===null)return null;
    await openTests({ id: sid });
    return saved;
  };
  if(authChecking)return <div className="authLoading">Loading secure workspace…</div>;
  if(!authUser)return <LoginPage onLogin={setAuthUser}/>;
  const allowedPages:string[]=authUser.pages||[];
  const title =
    tab === "summary"
      ? "Summary"
      : tab === "home"
      ? "Executive Overview"
      : tab === "alerts"
      ? "Predictive Insights"
      : tab === "dashboard"
      ? "Overview"
      : tab === "new"
        ? "Incoming Material Receipt"
        : tab === "detail"
          ? "Batch Quality Record"
          : tab === "config"
            ? "Configuration & Quality Masters"
            : tab === "sqi"
              ? "Supplier Quality Intelligence"
            : tab === "attention"
              ? "Attention Cockpit"
              : tab === "analysis"
                ? "Batch & Quality Analysis"
              : tab === "report"
                ? (reportSection==="resampling-workload"?"Resampling Workload":reportSection==="worklist"?"Worklist":reportSection==="daily"?"Daily Report":reportSection==="elements"?"Element Reports":reportSection==="calendar"?"MID Calendar":reportSection==="ilog"?"iLog":reportSection==="self-service"?"Self Service Reporting":reportSection==="tat"?"TAT Report":reportSection==="tat-summary"?"TAT Summary":reportSection==="supplier"?"Supplier Performance":"FA Sample Report")
                : tab === "users"
                  ? "User Management"
                : tab === "docs"
                  ? "FA-IQM Documentation"
                  : "Incoming Receipts";
  const navigateBreadcrumb=(page:string)=>{setTab(page);window.scrollTo({top:0,behavior:'instant'});};
  const breadcrumbs:BreadcrumbItem[]=[];
  const canHome=allowedPages.includes('dashboard')||allowedPages.includes('home');
  if(canHome)breadcrumbs.push({label:'Home',icon:'home',go:()=>navigateBreadcrumb('home')});
  if(tab==='detail'||tab==='new'){
    if(allowedPages.includes('receipts'))breadcrumbs.push({label:'Receipts',icon:'receipts',go:()=>navigateBreadcrumb('receipts')});
    breadcrumbs.push({label:tab==='detail'?'Batch Quality Record':'New Receipt',icon:'receipts'});
  }else if(tab==='report'){
    breadcrumbs.push({label:'Report',icon:'report',go:()=>{setReportSection('sample');navigateBreadcrumb('report');}});
    const section=reportSection==='resampling-workload'?{label:'Resampling Workload',icon:'report'}:reportSection==='worklist'?{label:'Worklist',icon:'report'}:reportSection==='daily'?{label:'Daily Report',icon:'report'}:reportSection==='elements'?{label:'Element Reports',icon:'analysis'}:reportSection==='calendar'?{label:'MID Calendar',icon:'tat'}:reportSection==='ilog'?{label:'iLog',icon:'report'}:reportSection==='tat'?{label:'TAT Report',icon:'tat'}:reportSection==='tat-summary'?{label:'TAT Summary',icon:'tat'}:reportSection==='supplier'?{label:'Supplier Performance',icon:'analysis'}:reportSection==='self-service'?{label:'Self Service Reporting',icon:'workbook'}:{label:'FA Sample Report',icon:'report'};
    breadcrumbs.push(section);
  }else if(tab==='sqi'||tab==='attention'){
    const section=tab==='sqi'?sqiSection:attentionSection;
    breadcrumbs.push({label:tab==='sqi'?'Supplier Quality Intelligence':'Attention Engine',icon:tab,go:()=>{if(tab==='sqi')setSqiSection('workbook');else setAttentionSection('workbook');navigateBreadcrumb(tab);}});
    breadcrumbs.push({label:section==='documents'?'Documents':'Workbook',icon:section==='documents'?'docs':'workbook'});
  }else if(tab!=='home'){
    const names:Record<string,string>={summary:'Summary',dashboard:'Overview',alerts:'Predictive Insights',receipts:'Receipts',analysis:'Analysis',config:'Configuration',docs:'Documentation',users:'User Management'};
    breadcrumbs.push({label:names[tab]||title,icon:tab});
  }
  return (
    <div className="app">
      <aside>
        <div className="brand">
          <div className="jswLogoPlate">
            <img src="/jsw-group-logo.webp" alt="JSW Group" />
          </div>
          <div className="brandProduct">
            <b>FA-IQM</b>
            <small>Incoming Quality Management</small>
          </div>
        </div>
        {[
          ["home", "Home"],
          ["summary", "Summary"],
          ["dashboard", "Overview"],
          ["alerts", "Predictive Insights"],
          ["receipts", "Receipts"],
          ["analysis", "Analysis"],
          ["sqi", "Supplier Quality Intelligence"],
          ["attention", "Attention Engine"],
          ["report", "Report"],
          ["config", "Configuration"],
          ["docs", "Documentation"],
          ["users", "User Management"],
        ].filter(([k])=>allowedPages.includes(k) || (["home","summary","alerts"].includes(k) && allowedPages.includes("dashboard")) || (k === "receipts" && allowedPages.includes("new"))).map(([k, l]) => (
          <React.Fragment key={k}><button
            className={tab === k || (k === "receipts" && (tab === "new" || tab === "detail")) ? "active" : ""}
            onClick={() => setTab(k === "receipts" && !allowedPages.includes("receipts") ? "new" : k)}
          >
            <SidebarIcon name={k}/><span className="sidebarNavText">{l}</span>
          </button>{k === "sqi" && tab === "sqi" && <nav className="sqiSidebarSubmenu" aria-label="Supplier Quality Intelligence submenu">
            <button type="button" className={sqiSection === "documents" ? "active" : ""} aria-current={sqiSection === "documents" ? "page" : undefined} onClick={() => { setSqiSection("documents"); window.scrollTo(0, 0); }}><SidebarIcon name="docs"/><span>Documents</span></button>
            <button type="button" className={sqiSection === "workbook" ? "active" : ""} aria-current={sqiSection === "workbook" ? "page" : undefined} onClick={() => { setSqiSection("workbook"); window.scrollTo(0, 0); }}><SidebarIcon name="workbook"/><span>Workbook</span></button>
          </nav>}{k === "attention" && tab === "attention" && <nav className="sqiSidebarSubmenu" aria-label="Attention Engine submenu">
            <button type="button" className={attentionSection === "documents" ? "active" : ""} aria-current={attentionSection === "documents" ? "page" : undefined} onClick={() => {setAttentionSection("documents"); window.scrollTo(0,0);}}><SidebarIcon name="docs"/><span>Documents</span></button>
            <button type="button" className={attentionSection === "workbook" ? "active" : ""} aria-current={attentionSection === "workbook" ? "page" : undefined} onClick={() => {setAttentionSection("workbook"); window.scrollTo(0,0);}}><SidebarIcon name="workbook"/><span>Workbook</span></button>
          </nav>}{k==="report"&&tab==="report"&&<nav className="sqiSidebarSubmenu" aria-label="Report submenu">{[["sample","FA Sample Report"],["calendar","MID Calendar"],["daily","Daily Report"],["worklist","Worklist"],["resampling-workload","Resampling Workload"],["elements","Element Reports"],["ilog","iLog"],["tat","TAT Report"],["tat-summary","TAT Summary"],["supplier","Supplier Performance"],["self-service","Self Service Reporting"]].map(([key,label])=><button type="button" key={key} className={reportSection===key?'active':''} aria-current={reportSection===key?'page':undefined} onClick={()=>{setReportSection(key);window.scrollTo(0,0);if(key==="self-service"){setSelfServiceError("");openSuperset(API,apiFetch).catch(e=>setSelfServiceError(e.message))}}}><SidebarIcon name={key==="tat"||key==="tat-summary"||key==="calendar"?"tat":key==="supplier"||key==="elements"?"analysis":key==="self-service"?"workbook":"report"}/><span>{label}</span></button>)}</nav>}</React.Fragment>
        ))}
        <div className="asideFoot">
          FERRO ALLOY STORE
          <br />
          <span>Integrated Steel Plant</span>
        </div>
      </aside>
      <DateUser.Provider value={authUser.id||authUser.username}><main>
        <header>
          <div className="pageHeaderIdentity">
            <h1>{title}</h1>
            <p>Ferro Alloy Store · Laboratory · Quality</p>
            <PageBreadcrumb items={breadcrumbs}/>
          </div>
          <div className="userMenu"><div className="userIdentity"><div className="userNameRow"><ReadingControls key={authUser.id||authUser.username} userId={authUser.id||authUser.username}/><b>{authUser.display_name}</b></div><small>{authUser.group_name}</small></div><button onClick={logout}>Sign Out</button></div>
        </header>
        {msg && (
          <div className="message" onClick={() => setMsg("")}>
            {msg} ×
          </div>
        )}
        <React.Suspense fallback={<p role="status">Loading page…</p>}>
        {pageKey && loadedPage !== pageKey ? (pageError ?
          <p role="alert">Unable to load page data. <button onClick={()=>setRetryPage(n=>n+1)}>Retry</button></p>
          : <p role="status">Loading data…</p>) : <>
        {tab === "home" && <ExecutiveHome userId={authUser.id||authUser.username} api={API} fetcher={apiFetch} openWorkflow={allowedPages.includes("receipts")?async(id)=>{if(!authUser.pages?.includes("receipts"))return;const response=await apiFetch(API+"/receipts/"+encodeURIComponent(id));if(!response.ok)return;setSelected(await response.json());setTests([]);setTab("detail")}:undefined} openBaseline={()=>{setOpenAlertBaseline(true);setTab("alerts")}}/> }
        {tab === "summary" && <Summary userId={authUser.id||authUser.username} api={API} fetcher={apiFetch} renderBatch={record=><BatchRecordPreviewContent r={record}/>}/>}
        {tab === "dashboard" && (
          <>
            <section className="panel design4Overview"><ReportHeading icon="chart">Incoming Quality Overview</ReportHeading><div className="cards design4OverviewCards">
              {[
                ["Total Receipts", dash.total],
                ["Pending Sampling", dash.pending_sampling],
                ["Lab Pending", dash.lab_pending],
                ["Quality Review", dash.under_review],
                ["On Hold", dash.on_hold],
                ["Released", dash.released],
                ["Rejected", dash.rejected],
              ].map(([a, b]) => (
                <button type="button" key={String(a)} className={`overviewFilterCard ${overviewFilter===overviewCategories[String(a)]?'selected':''}`} aria-pressed={overviewFilter===overviewCategories[String(a)]} aria-controls="overview-receipt-grid" aria-label={`Filter batches: ${a}`} onClick={()=>setOverviewFilter(overviewCategories[String(a)])}><BatchInfoTile label={String(a)} value={b ?? 0} icon={overviewIcons[String(a)] || "chart"}/></button>
              ))}
            </div></section>
            <section className="panel design4Section">
              <ReportHeading icon="list">Incoming Batches · {Object.keys(overviewCategories).find(label=>overviewCategories[label]===overviewFilter)}</ReportHeading>
              <p className="muted">Latest 500 matching receipts. Search to find other receipts in this category.</p>
              <div id="overview-receipt-grid"><ReceiptTable overview={overviewFilter} rows={receipts} remoteSearch={apiFetch} open={openReceipt} resample={allowedPages.includes("new")?beginResampling:undefined} /></div>
            </section>
          </>
        )}
        {tab === "receipts" && (
          <>
            <section className="panel blockedReceiptPanel">
              <div className="panelTitle">
                <div><h2>Blocked Batches</h2><p className="muted">Batches awaiting sampling, laboratory completion, quality review, or another release decision.</p></div>
                <div className="panelTitleActions"><Badge>{blockedReceipts.length} BLOCKED</Badge>{allowedPages.includes("new") && <button className="primary" onClick={() => {setForm({plant_id:"",sms_id:"",store_id:"",material_id:"",supplier_id:"",supplier_batch_no:"",internal_batch_no:"",po_no:"",grn_no:"",vehicle_no:"",quantity:20,uom:"MT",receipt_datetime:localDateTime()});setTab("new")}}>+ New Receipt</button>}</div>
              </div>
              <ReceiptTable rows={blockedReceipts} open={openReceipt} resample={allowedPages.includes("new")?beginResampling:undefined} emptyText="No batches are currently blocked." />
            </section>
            <section className="panel">
              <div className="panelTitle"><div><h2>Material Receipt Register</h2><p className="muted">Complete register of incoming material receipts and their current quality status.</p></div></div>
              <ReceiptTable rows={receipts} open={openReceipt} resample={allowedPages.includes("new")?beginResampling:undefined} />
            </section>
          </>
        )}
        {tab === "new" && (
          <section className="panel formPanel">
            <h2>{form.resample_of_id?"Create Resampling Record":"Create Incoming Receipt"}</h2>
            <p className="muted">
              {form.resample_of_id?"The source receipt specification is retained. A new workflow and fresh lab results will be recorded. The quantity is a reference to the original delivery, not additional incoming material.":"The system resolves and locks the approved specification effective on the receipt transaction date."}
            </p>
            <form onSubmit={createReceipt} className="formgrid">
              <label>
                Plant Location
                <select
                  required
                  disabled={!!form.resample_of_id}
                  value={form.plant_id}
                  onChange={(e) =>
                    setForm({
                      ...form,
                      plant_id: e.target.value,
                      sms_id: "",
                      store_id: "",
                    })
                  }
                >
                  <option value="">Select plant</option>
                  {plants
                    .filter((x) => x.active)
                    .map((x) => (
                      <option key={x.id} value={x.id}>
                        {x.plant_code} · {x.plant_name}
                      </option>
                    ))}
                </select>
              </label>
              <label>
                SMS Location
                <select
                  required
                  disabled={!!form.resample_of_id||!form.plant_id}
                  value={form.sms_id}
                  onChange={(e) =>
                    setForm({ ...form, sms_id: e.target.value, store_id: "" })
                  }
                >
                  <option value="">Select SMS</option>
                  {smsLocations
                    .filter((x) => x.active && x.plant_id === form.plant_id)
                    .map((x) => (
                      <option key={x.id} value={x.id}>
                        {x.sms_code} · {x.sms_name}
                      </option>
                    ))}
                </select>
              </label>
              <label>
                Store Location
                <select
                  required
                  disabled={!!form.resample_of_id||!form.sms_id}
                  value={form.store_id}
                  onChange={(e) =>
                    setForm({ ...form, store_id: e.target.value })
                  }
                >
                  <option value="">Select store</option>
                  {stores
                    .filter((x) => x.active && x.sms_id === form.sms_id)
                    .map((x) => (
                      <option key={x.id} value={x.id}>
                        {x.store_code} · {x.store_name}
                      </option>
                    ))}
                </select>
              </label>
              <label>
                Material
                <select
                  required
                  disabled={!!form.resample_of_id}
                  value={form.material_id}
                  onChange={(e) =>
                    setForm({ ...form, material_id: e.target.value })
                  }
                >
                  <option value="">Select material</option>
                  {materials.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.material_code} · {m.material_name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Supplier
                <select
                  required
                  disabled={!!form.resample_of_id}
                  value={form.supplier_id}
                  onChange={(e) =>
                    setForm({ ...form, supplier_id: e.target.value })
                  }
                >
                  <option value="">Select supplier</option>
                  {suppliers.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.supplier_code} · {s.supplier_name}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Receipt / Transaction Date
                <input
                  required
                  type="datetime-local"
                  value={form.receipt_datetime}
                  onChange={(e) =>
                    setForm({ ...form, receipt_datetime: e.target.value })
                  }
                />
                <span className="hint">
                  Specification validity is evaluated against this timestamp.
                </span>
              </label>
              {[
                ["supplier_batch_no", "Supplier Batch No"],
                ["internal_batch_no", "Internal Batch No"],
                ["po_no", "PO No"],
                ["grn_no", "GRN No"],
                ["vehicle_no", "Vehicle No"],
              ].map(([k, l]) => (
                <label key={k}>
                  {l}
                  <input
                    required={!['vehicle_no', 'grn_no'].includes(k)}
                    disabled={!!form.resample_of_id}
                    value={form[k]}
                    onChange={(e) => setForm({ ...form, [k]: e.target.value,
                      ...(k==="internal_batch_no"?{auto_internal_batch:false}:{}) })}
                  />
                  {k==="internal_batch_no" && !form.resample_of_id && form.auto_internal_batch!==false &&
                    <span className="hint">{form.auto_internal_batch?"Unique suggestion · Edit to use your own batch number.":batchHint}</span>}
                </label>
              ))}
              <label>
                Quantity
                <input
                  type="number"
                  min="0.001"
                  required
                  step=".001"
                  value={form.quantity}
                  onChange={(e) =>
                    setForm({ ...form, quantity: Number(e.target.value) })
                  }
                />
              </label>
              <label>
                UOM
                <input
                  value={form.uom}
                  onChange={(e) => setForm({ ...form, uom: e.target.value })}
                />
              </label>
              <div className="full resampleNotice">
                <div><b>Material ID</b> <code>{identityCheck?.key===identityKey?identityCheck.material_identity:"—"}</code></div>
                {identityError&&<p className="muted">{identityError}</p>}
                {identityCheck?.key===identityKey&&<><p>Sampling sequence: <b>{form.resample_of_id?identityCheck.next_sequence:identityCheck.existing?"Existing record found":0}</b></p>
                  {identityCheck.existing&&!form.resample_of_id&&<><p><b>{identityCheck.can_resample?"Sampling already done. Need Resampling?":"A receipt with this Material ID already exists and is awaiting sampling."}</b></p>
                  {identityCheck.can_resample&&<button type="button" className="primary" onClick={()=>beginResampling(identityCheck.source_id)}>Yes, Resampling</button>}{allowedPages.includes("receipts")&&<button type="button" onClick={()=>openReceipt(identityCheck.latest_id)}>Open existing receipt</button>}</>}
                  {form.resample_of_id&&<><p>Source receipt: <b>{form.source_receipt_no||"—"}</b>. Resampling creates a separate record, keeping previous sampling and results unchanged.</p>{!identityCheck.can_resample&&<p>A matching receipt is awaiting sampling. Continue that receipt before creating another resampling record.</p>}{identityCheck.can_resample&&identityCheck.source_id!==form.resample_of_id&&<><p>A newer sampling record exists. Only the latest sequence can be resampled.</p><button type="button" onClick={()=>beginResampling(identityCheck.source_id)}>Use latest receipt</button></>}</>}</>}
              </div>
              <div className="full actions">
                <button type="button" onClick={() => setTab("receipts")}>
                  Cancel
                </button>
                <button className="primary" disabled={receiptBusy||identityCheck?.key!==identityKey||(identityCheck?.existing&&!form.resample_of_id)||(!!form.resample_of_id&&(!identityCheck?.can_resample||identityCheck.source_id!==form.resample_of_id))}>{receiptBusy?"Creating…":form.resample_of_id?"Create Resampling Record":"Create Receipt"}</button>
              </div>
            </form>
          </section>
        )}
        {tab === "detail" && selected && (
          <Detail
            r={selected}
            act={act}
            tests={tests}
            setTests={setTests}
            openTests={openTests}
            saveTests={saveTests}
            resample={allowedPages.includes("new")?beginResampling:undefined}
          />
        )}
        {tab === "config" && <ConfigPage notify={setMsg} />}{" "}
        {tab === "alerts" && <AlertsDashboard initialBaseline={openAlertBaseline} onBaselineOpened={()=>setOpenAlertBaseline(false)} api={API} fetcher={apiFetch} canManage={allowedPages.includes("config")}/>}
        {tab === "attention" && <>
          {attentionSection === "documents" && <AttentionDocuments openWorkbook={() => {setAttentionSection("workbook"); window.scrollTo(0,0);}}/>}
          <div hidden={attentionSection !== "workbook"}><AttentionPage notify={setMsg} resample={allowedPages.includes("new")?beginResampling:undefined}/></div>
        </>}
        {tab === "sqi" && <>
          {sqiSection === "documents" && <SqiDocuments openWorkbook={() => { setSqiSection("workbook"); window.scrollTo(0, 0); }}/>}
          <div hidden={sqiSection !== "workbook"}><SupplierQualityIntelligence api={API} fetcher={apiFetch} /></div>
        </>}
        {tab === "analysis" && (
          <AnalysisPage userId={authUser.id||authUser.username} resample={allowedPages.includes("new")?beginResampling:undefined} materials={materials} suppliers={suppliers} notify={setMsg} />
        )}
        {tab === "report" && (
          <ReportPage key={reportSection} userId={authUser.id||authUser.username} selfServiceError={selfServiceError} section={reportSection} resample={allowedPages.includes("new")?beginResampling:undefined} openReceipt={openReceipt} materials={materials} suppliers={suppliers} />
        )}
        {tab === "docs" && <DocumentationPage />}
        {tab === "users" && <UserManagement notify={setMsg} />}
        </>}
        </React.Suspense>
      </main></DateUser.Provider>
    </div>
  );
}

const formatBytes=(value:number)=>value>=1024*1024?`${(value/(1024*1024)).toFixed(1)} MB`:value>=1024?`${(value/1024).toFixed(1)} KB`:`${value||0} B`;
function DataModelDocumentation(){
  const [data,setData]=useState<any>(null),[error,setError]=useState(""),[loading,setLoading]=useState(true),[refreshing,setRefreshing]=useState(false);
  useEffect(()=>{apiFetch(API+"/documentation/data-model").then(async response=>{const body=await response.json();if(!response.ok)throw new Error(body.detail||"Unable to load saved model");setData(body.snapshot)}).catch(reason=>setError(reason.message)).finally(()=>setLoading(false))},[]);
  const refresh=async()=>{setRefreshing(true);setError("");try{const response=await apiFetch(API+"/documentation/data-model/refresh",{method:"POST"}),body=await response.json();if(!response.ok)throw new Error(body.detail||"Refresh failed");setData(body.snapshot)}catch(e){setError(e instanceof Error?e.message:"Refresh failed")}finally{setRefreshing(false)}};
  const toolbar=<><div className="topologyToolbar"><div><span className="topologyOverline">DATABASE MAP</span><h2>Data Model & Statistics</h2><p>Saved schema, relationships and exact row counts from the active application database.</p></div><button className="primary" disabled={loading||refreshing} onClick={refresh}>{refreshing?'Fetching model & statistics…':'Refresh model & statistics'}</button></div><div className="topologySummary"><span>{data?'Saved snapshot':'No saved snapshot'}</span>{data&&<time dateTime={data.generated_at}>Last refreshed: {new Date(data.generated_at).toLocaleString()}</time>}</div>{error&&<p role="alert" className="message">{error} {data?'The last saved snapshot remains visible.':''}</p>}</>;
  if(!data)return <>{toolbar}<p>{loading?'Loading last refreshed model…':'Click Refresh model & statistics to inspect the connected database and save a snapshot.'}</p></>;
  return <>{toolbar}<div className="workflowDocCallout"><strong>Connected database at refresh: {data.connection?.database}</strong><p>PostgreSQL · {data.connection?.host}:{data.connection?.port} · Schema: {data.connection?.schema}</p><small>{data.connection?.version}</small><p>The connection and statistics describe the saved refresh, not a live monitor. Refresh after changing databases. Counts are read sequentially and may change during active transactions.</p></div>
    <div className="dbSummaryCards"><div><span>Tables</span><strong>{data.table_count}</strong></div><div><span>Total Rows</span><strong>{data.total_rows.toLocaleString()}</strong></div><div><span>Database Size</span><strong>{formatBytes(data.database_bytes)}</strong></div><div><span>Table / Index</span><strong>{formatBytes(data.table_bytes)} / {formatBytes(data.index_bytes)}</strong></div></div>
    <DataModelGraph data={data}/>
    <WikiSection title="Database Statistics"><p>Saved exact row counts and PostgreSQL storage allocation at the displayed refresh time. Table sizes include auxiliary storage; index sizes include all table indexes. Database size includes system objects and other schemas.</p><DataGrid rows={data.tables} searchText={(table)=>`${table.name} ${table.columns.map((column:any)=>column.name).join(" ")}`} sortOptions={[["Table",table=>table.name],["Rows",table=>table.row_count],["Table size",table=>table.table_bytes],["Index size",table=>table.index_bytes],["Indexes",table=>table.indexes.length]]} initialPageSize={25} exportName="database-statistics">{gridRows=><div className="tablewrap"><FilterableTable><thead><tr><th>Table</th><th>Rows</th><th>Columns</th><th>Relationships</th><th>Indexes</th><th>Table Size</th><th>Index Size</th><th>Total Allocated</th></tr></thead><tbody>{gridRows.map((table:any)=><tr key={table.name}><td><b>{table.name}</b></td><td>{table.row_count.toLocaleString()}</td><td>{table.columns.length}</td><td>{table.foreign_keys.length}</td><td>{table.indexes.length}<br/><small>{table.indexes.map((index:any)=>index.name).join(", ")||"—"}</small></td><td>{formatBytes(table.table_bytes)}</td><td>{formatBytes(table.index_bytes)}</td><td>{formatBytes(table.table_bytes+table.index_bytes)}</td></tr>)}</tbody></FilterableTable></div>}</DataGrid></WikiSection>
  </>;
}

function DocumentationPage() {
  const [section, setSection] = useState("overview");
  const nav = [
    ["overview", "Overview"],
    ["configuration", "Configuration Guide"],
    ["logic", "Application Logic"],
    ["user", "User Guide"],
    ["pdf-guide", "PDF Working Guide"],
    ["statuses", "Quality & Workflow Status"],
    ["system-flow", "System Flow"],
    ["api", "API Documentation"],
    ["data-model", "Data Model"],
  ];
  return (
    <div className="wikiLayout">
      <nav className="wikiNav">
        <div className="wikiNavTitle">Documentation</div>
        {nav.map(([key, label]) => (
          <button
            key={key}
            className={section === key ? "active" : ""}
            onClick={() => setSection(key)}
          >
            {label}
          </button>
        ))}
      </nav>
      <article className="wikiArticle">
        {section === "pdf-guide" && <><div className="wikiHero"><span className="eyebrow">OPERATOR WORKING GUIDE</span><h2>PDF Working Guide</h2><p>Read the complete guide here or download a copy for offline use.</p></div><WorkingGuideDownload initiallyOpen/></>}
        {section === "overview" && (
          <>
            <div className="wikiHero">
              <span className="eyebrow">FA-IQM KNOWLEDGE BASE</span>
              <h2>Incoming Quality Management, explained</h2>
              <p>
                This documentation is written for store users, laboratory teams,
                quality managers, administrators, auditors and developers.
              </p>
            </div>
            <WorkingGuideDownload/>
            <WikiSection title="What the application does">
              <p>
                FA-IQM controls the incoming-quality journey for ferro-alloy
                materials: receipt, sampling, laboratory testing, result
                evaluation, quality disposition and release. Every receipt is
                tied to the material specification version that applied when the
                transaction was created.
              </p>
            </WikiSection>
            <div className="wikiCards">
              <WikiCard
                title="Business users"
                text="Follow a batch from receipt through release, understand exceptions and use the Material Quality Register."
              />
              <WikiCard
                title="Quality teams"
                text="Maintain specifications, enter results, investigate attention events and retain auditable decisions."
              />
              <WikiCard
                title="Technical users"
                text="Use the API, versioned configuration and traceable data model to integrate and extend FA-IQM."
              />
            </div>
            <WikiSection title="Core principles">
              <ul>
                <li>
                  Historical transactions never change when a specification is
                  revised.
                </li>
                <li>
                  The latest material specification version applies to new
                  transactions.
                </li>
                <li>
                  Specification failure remains authoritative; statistical
                  attention is advisory.
                </li>
                <li>
                  Every attention signal retains its receipt, sample, result,
                  specification and configuration lineage.
                </li>
              </ul>
            </WikiSection>
          </>
        )}
        {section === "configuration" && (
          <>
            <WikiTitle
              title="Configuration Guide"
              intro="Set up master data in this order so transactional users always see valid choices."
            />
            <WikiSection title="1. Configure the Plant hierarchy">
              <ol><li>Open <b>Configuration</b> from the main sidebar and keep the <b>Masters</b> tab selected.</li><li>Select <b>Plant</b> in the master-data sidebar.</li><li>Enter a unique Plant Code and Plant Name, then choose <b>Add Plant</b>.</li><li>Under SMS Locations, select the parent plant, enter the SMS code/name and add it.</li><li>Under Store Locations, select the parent SMS, enter the store code/name and add it.</li><li>Confirm every row displays <b>ACTIVE</b>. These choices will cascade on New Receipt.</li></ol>
              <DocScreenshot src="/docs/config-plant.png" alt="Plant, SMS and Store configuration screen" caption="Plant configuration: create the hierarchy from Plant to SMS to Store." />
            </WikiSection>
            <WikiSection title="2. Configure Materials and Suppliers">
              <ol><li>Select <b>Material</b> in the Masters sidebar.</li><li>Enter a unique Material Code, business-friendly Material Name, Description and Base UOM.</li><li>Choose <b>Add Material</b> and confirm it appears in the register.</li><li>Select <b>Supplier</b>, enter a unique supplier code and name, and choose <b>Add Supplier</b>.</li><li>Use Disable only when a supplier must not be selected for new receipts; historical receipts remain unchanged.</li></ol>
              <DocScreenshot src="/docs/config-material.png" alt="Material Master configuration screen" caption="Material Master: maintain identity and unit of measure independently from specifications." />
            </WikiSection>
            <WikiSection title="3. Configure Attribute Groups and Attributes">
              <ol><li>Select <b>Quality Attributes</b> in the Masters sidebar.</li><li>Create an Attribute Group such as Chemistry, Physical Properties or Visual Inspection.</li><li>In Quality Attributes, select the group before entering an attribute.</li><li>Enter a unique code, name and type: Numeric, Category or Yes/No.</li><li>For Numeric, enter UOM and decimal places. For Category, enter comma-separated allowed values.</li><li>Add the attribute and confirm it appears only when its group is selected.</li></ol>
              <DocScreenshot src="/docs/config-attributes.png" alt="Attribute Groups and Quality Attributes configuration" caption="Quality Attributes: group attributes first, then define their data type and validation options." />
            </WikiSection>
            <WikiSection title="4. Create or revise a Quality Specification">
              <ol><li>Open the top-level <b>Quality Spec Sheet</b> tab.</li><li>Select a material. If a specification exists, its latest version and attribute values load automatically.</li><li>Review the read-only <b>New Version</b> number.</li><li>Select an Attribute Group to add its available attributes.</li><li>Enter Minimum, mandatory Aim and Maximum for numeric attributes, or the required target for Category/Yes-No.</li><li>Modify values or use Remove to delete an attribute from the new version.</li><li>Choose <b>Save New Version</b>. The new version becomes enabled; the previous version is retained as disabled history.</li></ol>
              <DocScreenshot src="/docs/config-specification.png" alt="Material Quality Specification configuration" caption="Quality Spec Sheet: edit a working copy and save it as the next immutable version." />
            </WikiSection>
            <WikiSection title="5. Configure the Attention Engine">
              <ol><li>Open <b>Attention Engine</b> from the main sidebar, then select its <b>Configuration</b> tab.</li><li>Keep LATEST_PER_REFERENCE unless repeated tests must be treated independently.</li><li>Set the rolling Baseline Window and Minimum Stable Baseline required before WE1-WE4 rules run.</li><li>Set the Near-Spec Margin and enable only the rules required by the quality process.</li><li>In Reference Identity Profiler, select the receipt field combination that identifies one physical supplier lot.</li><li>Review population, duplicate and collision statistics before saving.</li><li>Choose <b>Save New Config Version</b>. Historical attention events retain their original configuration version.</li></ol>
              <DocScreenshot src="/docs/config-attention.png" alt="Attention Engine configuration and reference profiler" caption="Attention configuration: test policy, baseline, rules and reference identity are version controlled." />
            </WikiSection>
            <WikiSection title="6. Reset data or load the demonstration dataset">
              <ol><li>Open <b>Configuration → Masters</b> and locate the data tools at the bottom of the master sidebar.</li><li>Use <b>Reset Master Data</b> when configuration must be cleared while preserving historical transactions.</li><li>Use <b>Reset Entire App</b> only when all masters, specifications, transactions, results, attention data and audit history must be permanently deleted.</li><li>Use <b>Load Demo Master Data</b> to populate only ferro-alloy masters and illustrative chemistry specifications while retaining existing transactions.</li><li>Use <b>Load Complete Demo Dataset</b> to replace operational data with 2 plants, 3 SMS, 3 stores, 8 ferroalloy materials, 12 suppliers, 10 elements, 8 illustrative specifications and 1,000 original MRs with linked resamples. Choose <b>Load Large Demo Data</b> for 50,100 original MRs and volume testing.</li><li>Read the confirmation dialog carefully. Reset Entire App and Load Demo Data both replace transaction data.</li><li>During demo generation, leave the page open until the success message appears.</li></ol>
              <DocScreenshot src="/docs/config-data-tools.svg" alt="Illustrated Configuration data tools" caption="Illustrated guide: master-only reset, full application reset and large demo-data generation have different data impacts." />
            </WikiSection>
            <WikiNote>
              Before using Reset Entire App or Load Demo Data, export or back up
              any information that must be retained. These actions cannot be
              undone from the application.
            </WikiNote>
            <WikiSection title="Specification values">
              <FilterableTable>
                <thead>
                  <tr>
                    <th>Type</th>
                    <th>Required configuration</th>
                    <th>Validation</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td>Numeric</td>
                    <td>Minimum, mandatory Aim, Maximum and UOM</td>
                    <td>Minimum ≤ Aim ≤ Maximum</td>
                  </tr>
                  <tr>
                    <td>Category</td>
                    <td>Allowed values and required target</td>
                    <td>Result must use a configured category</td>
                  </tr>
                  <tr>
                    <td>Yes / No</td>
                    <td>Required target state</td>
                    <td>Result is evaluated against the configured state</td>
                  </tr>
                </tbody>
              </FilterableTable>
            </WikiSection>
            <WikiNote>
              Use unique plant, material, supplier, attribute-group and
              attribute codes. Codes are normalized to uppercase where
              applicable.
            </WikiNote>
          </>
        )}
        {section === "logic" && (
          <>
            <WikiTitle
              title="Application Logic"
              intro="How FA-IQM chooses specifications, moves transactions and produces attention."
            />
            <WikiSection title="Receipt and specification resolution">
              <ol>
                <li>
                  The user chooses Plant → SMS → Store, material and supplier.
                </li>
                <li>
                  The backend selects the latest material specification whose
                  creation time is not later than the receipt time.
                </li>
                <li>
                  The exact specification ID and version are stored on the
                  receipt.
                </li>
                <li>
                  Later specification versions apply only to new transactions;
                  the historical receipt remains locked.
                </li>
              </ol>
            </WikiSection>
            <WikiSection title="Quality workflow">
              <div className="logicFlow">
                Draft Receipt <b>→</b> Pending Sampling <b>→</b> Sample Created{" "}
                <b>→</b> Laboratory <b>→</b> Results Submitted <b>→</b> Quality
                Review <b>→</b> Released / Rejected
              </div>
              <p>
                Mandatory laboratory results must be entered before submission.
                Numeric results are checked against minimum and maximum.
                Category and Boolean results are checked against the configured
                target. Once submitted, results are immutable: the UI becomes
                read-only and the API rejects subsequent edits.
              </p>
            </WikiSection>
            <WikiSection title="Reference consolidation and SPC/SQC">
              <ul><li><b>Composite reference:</b> users can combine Supplier Batch, Internal Batch, GRN, PO, Vehicle, Receipt, Plant, SMS and Store identifiers.</li><li><b>Blank selected fields:</b> the unique receipt number is used so unrelated blank references are never merged.</li><li><b>All:</b> retains every numerical observation within a matching reference.</li><li><b>Latest:</b> retains the newest numerical result per attribute and reference.</li><li><b>Average mean:</b> produces one mean value per attribute and reference.</li><li><b>SPC/SQC:</b> displays count, mean, population sigma, three-sigma control limits and Cpk where specification limits permit calculation.</li></ul>
            </WikiSection>
            <WikiSection title="Attention Engine">
              <ul>
                <li>
                  <b>Independent reference:</b> defaults to supplier batch,
                  falling back to internal batch and receipt number.
                </li>
                <li>
                  <b>Retests:</b> default policy is the deterministic latest
                  eligible result per reference and attribute.
                </li>
                <li>
                  <b>Numeric:</b> specification failure and near-limit checks
                  always work; WE1–WE4 require the configured minimum baseline.
                </li>
                <li>
                  <b>Category/Boolean:</b> uses target mismatch, consecutive
                  adverse and adverse-rate rules—never numeric sigma rules.
                </li>
                <li>
                  <b>Idempotency:</b> rerunning the same configuration and
                  evidence cannot duplicate an event.
                </li>
              </ul>
            </WikiSection>
            <WikiSection title="Severity">
              <FilterableTable>
                <thead>
                  <tr>
                    <th>Severity</th>
                    <th>Meaning</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td>CRITICAL</td>
                    <td>
                      Specification failure or a severe statistical signal
                      requiring immediate review.
                    </td>
                  </tr>
                  <tr>
                    <td>HIGH</td>
                    <td>Strong repeat or rate signal.</td>
                  </tr>
                  <tr>
                    <td>MEDIUM</td>
                    <td>Developing pattern that requires investigation.</td>
                  </tr>
                  <tr>
                    <td>WATCH</td>
                    <td>
                      Early warning, such as proximity to a specification limit.
                    </td>
                  </tr>
                </tbody>
              </FilterableTable>
            </WikiSection>
          </>
        )}
        {section === "statuses" && <WorkflowStatusDocumentation/>}
        {section === "system-flow" && <SystemFlowDocumentation/>}
        {section === "user" && (
          <>
            <WikiTitle
              title="User Guide"
              intro="Day-to-day instructions for store, laboratory and quality users."
            />
            <UpdatedWorkflowGuide/>
            <WikiSection title="Common messages">
              <FilterableTable>
                <thead>
                  <tr>
                    <th>Message</th>
                    <th>What to do</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td>No specification existed</td>
                    <td>
                      Create a material quality specification before creating
                      the receipt, or correct the receipt date.
                    </td>
                  </tr>
                  <tr>
                    <td>All mandatory results are required</td>
                    <td>Enter every mandatory result and submit again.</td>
                  </tr>
                  <tr>
                    <td>Quality results are locked</td>
                    <td>Submitted or approved results are immutable. Create an authorised retest sample rather than editing the completed result.</td>
                  </tr>
                  <tr>
                    <td>No attention events</td>
                    <td>
                      Confirm submitted/approved results exist, then run
                      Attention Evaluation.
                    </td>
                  </tr>
                  <tr>
                    <td>Insufficient baseline</td>
                    <td>
                      The process does not yet have enough independent
                      references for stable statistical rules; specification
                      checks still apply.
                    </td>
                  </tr>
                </tbody>
              </FilterableTable>
            </WikiSection>
          </>
        )}
        {section === "api" && (
          <>
            <WikiTitle
              title="API Documentation"
              intro="The FastAPI service is available under /api/v1. Interactive OpenAPI documentation is available at /docs."
            />
            <div className="apiLinkRow">
              <a
                href={API_ROOT + "/docs"}
                target="_blank"
                className="primary apiLink"
              >
                Open Swagger UI ↗
              </a>
              <a
                href={API_ROOT + "/openapi.json"}
                target="_blank"
                className="apiLink"
              >
                OpenAPI JSON ↗
              </a>
            </div>
            <ApiGroup
              title="Transactions"
              rows={[
                ["GET", "/receipts", "List receipt transactions"],
                [
                  "POST",
                  "/receipts",
                  "Create and lock a receipt to its specification",
                ],
                ["GET", "/receipts/{id}", "Batch Quality Record detail"],
                ["POST", "/receipts/{id}/submit", "Submit a draft receipt"],
                ["POST", "/receipts/{id}/samples", "Create a sample"],
                ["PUT", "/samples/{id}/results", "Save laboratory results"],
                [
                  "POST",
                  "/samples/{id}/results/submit",
                  "Validate and submit results",
                ],
                [
                  "POST",
                  "/receipts/{id}/disposition",
                  "Accept, accept with deviation, hold or reject a batch",
                ],
              ]}
            />
            <ApiGroup
              title="Configuration"
              rows={[
                ["GET/POST", "/config/materials", "Material master"],
                ["GET/POST", "/config/suppliers", "Supplier master"],
                ["GET/POST", "/config/plants", "Plant master"],
                ["GET/POST", "/config/sms-locations", "Plant-to-SMS mapping"],
                ["GET/POST", "/config/store-locations", "SMS-to-store mapping"],
                ["GET/POST", "/config/attribute-groups", "Attribute groups"],
                [
                  "GET/POST",
                  "/config/quality-attributes",
                  "Quality attributes",
                ],
                [
                  "GET/POST",
                  "/config/specifications",
                  "Specification versions and history",
                ],
                ["POST", "/config/reset-masters", "Archive active masters while preserving transactions"],
                ["POST", "/config/reset-app", "Permanently delete all application data"],
                ["POST", "/config/load-demo-masters", "Load or restore matching ferroalloy masters without replacing transactions"],
                ["POST", "/config/load-demo-complete", "Replace operational data with full ferroalloy masters, specifications and 1,000 original MRs"],
                ["POST", "/config/load-demo", "Replace data with the full lifecycle demonstration dataset (50,100 original MRs)"],
              ]}
            />
            <ApiGroup
              title="Analysis"
              rows={[
                ["GET", "/analysis/batches", "Search receipt references and calculate numerical trends or SPC/SQC statistics"],
                ["QUERY", "reference_fields", "Comma-separated receipt fields forming the composite reference identity"],
                ["QUERY", "consolidation=ALL|LATEST|MEAN", "Control repeated observations for the same reference"],
                ["QUERY", "supplier_id, material_id, search", "Limit results using supplier and receipt attributes"],
              ]}
            />
            <ApiGroup
              title="Attention Engine and Reports"
              rows={[
                [
                  "GET",
                  "/attention/summary?view=material|supplier",
                  "Attention Cockpit aggregation",
                ],
                ["GET", "/attention/events", "Filterable event register"],
                [
                  "GET",
                  "/attention/events/{id}",
                  "Rule evidence and source lineage",
                ],
                [
                  "POST",
                  "/attention/events/{id}/acknowledge",
                  "Acknowledge an event",
                ],
                [
                  "GET/PUT",
                  "/attention/config",
                  "Read or version engine configuration",
                ],
                [
                  "GET",
                  "/attention/reference-profiler",
                  "Reference-field quality statistics",
                ],
                ["POST", "/attention/evaluate", "Run deterministic evaluation"],
                [
                  "GET",
                  "/attention/reports/R01…R05",
                  "Structured attention reports",
                ],
                [
                  "GET",
                  "/reports/material-quality-register",
                  "Receipt-based quality register",
                ],
              ]}
            />
            <WikiNote>
              Requests and responses use JSON. Validation errors use HTTP
              400/409 with a <code>detail</code> message. Missing resources use
              HTTP 404.
            </WikiNote>
          </>
        )}
        {section === "data-model" && <DataModelDocumentation />}
      </article>
    </div>
  );
}

function WikiTitle({ title, intro }: { title: string; intro: string }) {
  return (
    <div className="wikiHero">
      <h2>{title}</h2>
      <p>{intro}</p>
    </div>
  );
}
function WikiSection({
  title,
  children,
}: {
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section className="wikiSection">
      <h2>{title}</h2>
      {children}
    </section>
  );
}
function WikiCard({ title, text }: { title: string; text: string }) {
  return (
    <div className="wikiCard">
      <h3>{title}</h3>
      <p>{text}</p>
    </div>
  );
}
function WikiNote({ children }: { children: React.ReactNode }) {
  return (
    <div className="wikiNote">
      <b>Note</b>
      {children}
    </div>
  );
}
function DocScreenshot({ src, alt, caption }: { src: string; alt: string; caption: string }) {
  return <figure className="docScreenshot"><img src={src} alt={alt} /><figcaption>{caption}</figcaption></figure>;
}
function WikiSteps({ items }: { items: string[][] }) {
  return (
    <div className="wikiSteps">
      {items.map(([n, title, text]) => (
        <div className="wikiStep" key={n}>
          <span>{n}</span>
          <div>
            <h3>{title}</h3>
            <p>{text}</p>
          </div>
        </div>
      ))}
    </div>
  );
}
function ApiGroup({ title, rows }: { title: string; rows: string[][] }) {
  return (
    <WikiSection title={title}>
      <DataGrid rows={rows} searchText={(row) => row.join(" ")} sortOptions={[["Endpoint", (row) => row[1]], ["Method", (row) => row[0]], ["Purpose", (row) => row[2]]]}>
      {(gridRows) =>
      <div className="tablewrap">
        <FilterableTable>
          <thead>
            <tr>
              <th>Method</th>
              <th>Endpoint</th>
              <th>Purpose</th>
            </tr>
          </thead>
          <tbody>
            {gridRows.map(([method, path, purpose]) => (
              <tr key={method + path}>
                <td>
                  <Badge>{method}</Badge>
                </td>
                <td>
                  <code>{path}</code>
                </td>
                <td>{purpose}</td>
              </tr>
            ))}
          </tbody>
        </FilterableTable>
      </div>
      }
      </DataGrid>
    </WikiSection>
  );
}

const ANALYSIS_REFERENCE_OPTIONS = [
  ["material_identity", "MID"],
  ["supplier_batch_no", "Supplier Batch"],
  ["internal_batch_no", "Internal Batch"],
  ["grn_no", "GRN No"],
  ["po_no", "PO No"],
  ["vehicle_no", "Vehicle No"],
  ["receipt_no", "Receipt No"],
  ["plant_code", "Plant"],
  ["sms_code", "SMS"],
  ["store_code", "Store"],
];

function AnalysisTrendChart({ series, selectedReference, spc }: any) {
  const [selectedPoint, setSelectedPoint] = useState<any>(null),
    [pointTab, setPointTab] = useState("SUPPLIER");
  const selectPoint = (point: any, index: number) => {
    setSelectedPoint({ ...point, chartIndex: index });
    setPointTab("SUPPLIER");
  };
  return (
    <div className="trendChartWrap">
      {series.baseline ? <BatchPlot series={series} spc={spc} inspect={selectPoint}/> :
        <LegacyTrend series={series} spc={spc} selectedReference={selectedReference} selectPoint={selectPoint}/>}
    {selectedPoint && (
      <div className="chartPointTooltip" style={{ left: `${Math.max(20, Math.min(80, (selectedPoint.chartIndex / Math.max(1,series.points.length-1)) * 100))}%` }}>
        <div className="chartPointTooltipHead"><div><b>{selectedPoint.reference_id}</b><small>{selectedPoint.receipt_no} · {selectedPoint.sample_no}</small></div><button type="button" aria-label="Close point details" onClick={() => setSelectedPoint(null)}>×</button></div>
        <div className="chartPointTabs">
          <button type="button" className={pointTab === "SUPPLIER" ? "active" : ""} onClick={() => setPointTab("SUPPLIER")}>Supplier Information</button>
          <button type="button" className={pointTab === "QUALITY" ? "active" : ""} onClick={() => setPointTab("QUALITY")}>Specification vs Actual</button>
        </div>
        {pointTab === "SUPPLIER" ? (
          <div className="chartPointDetails">
            <span>Supplier<b>{selectedPoint.supplier_code || "—"} · {selectedPoint.supplier_name || "—"}</b></span>
            <span>Supplier Batch<b>{selectedPoint.supplier_batch_no || "—"}</b></span>
            <span>Internal Batch<b>{selectedPoint.internal_batch_no || "—"}</b></span>
            <span>Material<b>{selectedPoint.material_code || "—"} · {selectedPoint.material_name || "—"}</b></span>
            <span>PO / GRN<b>{selectedPoint.po_no || "—"} / {selectedPoint.grn_no || "—"}</b></span>
            <span>Vehicle<b>{selectedPoint.vehicle_no || "—"}</b></span><span>Sampling sequence<b>{selectedPoint.resample_sequence??0}</b></span><span>Material ID<b>{selectedPoint.material_identity||"—"}</b></span>
            <span>Result Date<b>{selectedPoint.date ? new Date(selectedPoint.date).toLocaleString() : "—"}</b></span>
            <span>Source Results<b>{selectedPoint.source_count || 1}</b></span>
          </div>
        ) : (
          <div className="chartPointQuality">
            <div><span>Attribute</span><b>{series.code} · {series.name}</b></div>
            <div><span>Specification</span><b>{selectedPoint.specification_version || "—"}</b></div>
            <div className="qualityComparison"><span>Minimum<b>{selectedPoint.lsl ?? "—"}</b></span><span>Aim<b>{selectedPoint.aim ?? "—"}</b></span><span>Maximum<b>{selectedPoint.usl ?? "—"}</b></span><span className={selectedPoint.status === "FAIL" ? "qualityActual fail" : "qualityActual pass"}>Actual<b>{selectedPoint.value} {series.uom || ""}</b></span></div>
            <Badge>{selectedPoint.status || "PENDING"}</Badge>
          </div>
        )}
      </div>
    )}
    </div>
  );
}

function LegacyTrend({series,selectedReference,spc,selectPoint}:any){
  const width = 720,
    height = 210,
    pad = 34;
  const points = series.points || [];
  const selectedReferencePoints = points.filter((point: any) => point.reference_id === selectedReference);
  const applicableAim = selectedReferencePoints[selectedReferencePoints.length - 1]?.aim ?? points[points.length - 1]?.aim;
  const extra = spc
    ? [series.stats?.lcl, series.stats?.ucl, applicableAim]
    : points.flatMap((point: any) => [point.lsl, point.usl, point.aim]);
  const values = [
    ...points.map((point: any) => Number(point.value)),
    ...extra.filter((value: any) => value != null).map(Number),
  ].filter(Number.isFinite);
  if (!values.length)
    return <div className="analysisNoData">No numerical results available.</div>;
  let low = Math.min(...values),
    high = Math.max(...values);
  if (low === high) {
    low -= Math.abs(low || 1) * 0.1;
    high += Math.abs(high || 1) * 0.1;
  }
  const margin = (high - low) * 0.12;
  low -= margin;
  high += margin;
  const x = (index: number) =>
    pad + (points.length < 2 ? (width - pad * 2) / 2 : (index * (width - pad * 2)) / (points.length - 1));
  const y = (value: number) => pad + ((high - value) * (height - pad * 2)) / (high - low);
  const line = points.map((point: any, index: number) => `${x(index)},${y(Number(point.value))}`).join(" ");
  const guides = spc
    ? [
        [series.stats?.ucl, "UCL", "#d9485f"],
        [series.stats?.mean, "Mean", "#213a8f"],
        [series.stats?.lcl, "LCL", "#d9485f"],
        [applicableAim, "Aim", "#18845b"],
      ]
    : [
        [points[points.length - 1]?.usl, "USL", "#d9485f"],
        [points[points.length - 1]?.aim, "Aim", "#213a8f"],
        [points[points.length - 1]?.lsl, "LSL", "#d9485f"],
      ];
  return <svg className="trendChart" viewBox={`0 0 ${width} ${height}`} role="img" aria-label={`${series.name} trend`}>
      {[0, 0.25, 0.5, 0.75, 1].map((ratio) => (
        <line key={ratio} x1={pad} x2={width - pad} y1={pad + ratio * (height - pad * 2)} y2={pad + ratio * (height - pad * 2)} className="chartGrid" />
      ))}
      {guides.map(([value, label, color]: any) =>
        value == null ? null : (
          <g key={label}>
            <line x1={pad} x2={width - pad} y1={y(Number(value))} y2={y(Number(value))} stroke={color} strokeDasharray="6 5" />
            <text x={width - pad + 4} y={y(Number(value)) + 3} fill={color}>{label}</text>
          </g>
        ),
      )}
      {points.length > 1 && <polyline points={line} className="trendLine" />}
      {points.map((point: any, index: number) => (
        <g key={`${point.reference_id}-${point.receipt_id}-${index}`} role="button" tabIndex={0} aria-label={`View ${series.name} details for ${point.reference_id}`} onClick={() => selectPoint(point, index)} onKeyDown={(event) => (event.key === "Enter" || event.key === " ") && selectPoint(point, index)}>
          <circle cx={x(index)} cy={y(Number(point.value))} r={point.reference_id === selectedReference ? 6 : 4} className={point.reference_id === selectedReference ? "trendPoint selected" : "trendPoint"} />
          <title>Click for supplier and quality details</title>
        </g>
      ))}
      <text x={pad} y={height - 7} className="chartAxisText">{points[0]?.reference_id || ""}</text>
      <text x={width - pad} y={height - 7} textAnchor="end" className="chartAxisText">{points[points.length - 1]?.reference_id || ""}</text>
    </svg>;
}

const WESTERN_ELECTRIC_RULES = [
  ["WE1", "One point beyond 3σ", "A single result is more than three standard deviations from the centre line."],
  ["WE2", "Two of three beyond 2σ", "Two of three consecutive results are beyond two standard deviations on the same side."],
  ["WE3", "Four of five beyond 1σ", "Four of five consecutive results are beyond one standard deviation on the same side."],
  ["WE4", "Eight on one side", "Eight consecutive results are all above or all below the centre line."],
];

function westernElectricViolations(series: any) {
  const points = series.points || [], meanValue = series.stats?.mean, sigma = series.stats?.sigma;
  if (meanValue == null || !sigma || points.length < 2) return [];
  const z = points.map((point: any) => (Number(point.value) - meanValue) / sigma);
  const violations: any[] = [];
  const add = (rule: string, index: number, start: number) => violations.push({
    rule, index, reference_id: points[index].reference_id, value: points[index].value,
    z_score: z[index], window: points.slice(start, index + 1).map((point: any) => point.reference_id).join(" → "),
  });
  z.forEach((score: number, index: number) => {
    if (Math.abs(score) > 3) add("WE1", index, index);
    if (index >= 2) {
      const window = z.slice(index - 2, index + 1);
      if (window.filter((value: number) => value > 2).length >= 2 || window.filter((value: number) => value < -2).length >= 2) add("WE2", index, index - 2);
    }
    if (index >= 4) {
      const window = z.slice(index - 4, index + 1);
      if (window.filter((value: number) => value > 1).length >= 4 || window.filter((value: number) => value < -1).length >= 4) add("WE3", index, index - 4);
    }
    if (index >= 7) {
      const window = z.slice(index - 7, index + 1);
      if (window.every((value: number) => value > 0) || window.every((value: number) => value < 0)) add("WE4", index, index - 7);
    }
  });
  return violations;
}

function WesternElectricPanel({ series }: any) {
  const rows = series.flatMap((item: any) => westernElectricViolations(item).map((violation: any) => ({ ...violation, code: item.code, name: item.name, uom: item.uom })));
  return <>
    <div className="weRuleCards">{WESTERN_ELECTRIC_RULES.map(([code, title, description]) => {
      const count = rows.filter((row: any) => row.rule === code).length;
      return <section className={count ? "weRuleCard alert" : "weRuleCard"} key={code}><strong className="design4CardHeading"><BatchIcon name={count ? "alert" : "shield"}/><span>{title}</span></strong><div className="design4RuleIcon"><Badge>{code}</Badge></div><span>{description}</span><b>{count} violation{count === 1 ? "" : "s"}</b></section>;
    })}</div>
    <section className="analysisChartCard">
      <div className="panelTitle"><div><ReportHeading icon="alert" level={3}>Detected Rule Violations</ReportHeading><p className="muted">Rules are evaluated chronologically for each numerical attribute using the displayed population mean and sigma.</p></div></div><ReportTiles><BatchInfoTile label="Signals" value={rows.length} icon="chart"/></ReportTiles>
      <DataGrid rows={rows} searchText={(row) => `${row.rule} ${row.code} ${row.name} ${row.reference_id} ${row.value} ${row.z_score} ${row.window}`} sortOptions={[["Rule", (row) => row.rule], ["Attribute", (row) => `${row.code} · ${row.name}`], ["Reference", (row) => row.reference_id], ["Value", (row) => Number(row.value)], ["Z-score", (row) => row.z_score], ["Evaluation Window", (row) => row.window]]} exportName="western-electric-violations">
      {(gridRows) => <div className="tablewrap"><FilterableTable><thead><tr><th>Rule</th><th>Attribute</th><th>Reference</th><th>Value</th><th>Z-score</th><th>Evaluation Window</th></tr></thead><tbody>{gridRows.map((row: any, index: number) => <tr key={`${row.code}-${row.rule}-${row.index}-${index}`}><td><Badge>{row.rule}</Badge></td><td><b>{row.code}</b><br/><small>{row.name}</small></td><td>{row.reference_id}</td><td>{Number(row.value).toFixed(3)} {row.uom}</td><td>{row.z_score.toFixed(2)}σ</td><td><small>{row.window}</small></td></tr>)}</tbody></FilterableTable>{!gridRows.length && <div className="empty">No Western Electric rule violations were detected in the selected population.</div>}</div>}
      </DataGrid>
    </section>
  </>;
}

function AnalysisObservationTable({ series, selectedReference }: any) {
  return <DataGrid rows={series.points || []}
    initialDirection="desc"
    searchText={(point) => `${point.reference_id} ${point.supplier_batch_no} ${point.internal_batch_no} ${point.specification_version} ${point.status} ${point.value}`}
    sortOptions={[["Result date", (point) => point.date], ["Reference", (point) => point.reference_id], ["Actual value", (point) => Number(point.value)], ["Status", (point) => point.status]]}
    exportName={`attribute-observations-${series.code}`}>
    {(rows) => <div className="tablewrap analysisObservationTable"><FilterableTable>
      <caption>{series.code} · {series.name} observations ({series.uom || "No UOM"})</caption>
      <thead><tr><th>Reference</th><th>Result date</th><th>Sampling sequence</th><th>Supplier batch</th><th>Internal batch</th><th>Specification</th><th>LSL</th><th>Aim</th><th>USL</th><th>Actual</th><th>Status</th><th>Source results</th></tr></thead>
      <tbody>{rows.map((point: any, index: number) => <tr key={index} className={(point.selected??(point.reference_id === selectedReference)) ? "selectedObservation" : ""}>
        <td><b>{point.reference_id}</b>{(point.selected??(point.reference_id === selectedReference)) && <small className="selectedObservationLabel">Selected reference</small>}</td>
        <td>{point.date ? new Date(point.date).toLocaleString() : "—"}</td>
        <td>{point.resample_sequence ?? 0}{Number(point.resample_sequence) > 0 ? " · Resample" : " · Initial"}</td>
        <td>{point.supplier_batch_no || "—"}</td><td>{point.internal_batch_no || "—"}</td><td>{point.specification_version || "—"}</td>
        <td>{point.lsl ?? "—"}</td><td>{point.aim ?? "—"}</td><td>{point.usl ?? "—"}</td><td><b>{point.value ?? "—"}</b></td>
        <td><Badge>{point.status || "PENDING"}</Badge></td><td>{point.source_count ?? 1}</td>
      </tr>)}</tbody>
    </FilterableTable>{!rows.length && <div className="empty">No observations match the selected grid filter.</div>}</div>}
  </DataGrid>;
}

function BatchAnalysisWorkspace({baseline,changeBaseline,batch,series,loading,consolidation,referenceFields,close,refresh}:any){
  const dialog=React.useRef<HTMLDialogElement>(null),body=React.useRef<HTMLDivElement>(null);
  const [tab,setTab]=useState("overview"),[attribute,setAttribute]=useState(""),[view,setView]=useState("CHART"),[control,setControl]=useState(true);
  useEffect(()=>{dialog.current?.showModal()},[]);
  useEffect(()=>{body.current?.scrollTo({top:0})},[tab,attribute]);
  const current=series.find((row:any)=>row.attribute_id===attribute)||series[0];
  const fmt=(n:any)=>n==null?"—":Number(n).toLocaleString(undefined,{maximumFractionDigits:5});
  const signals=current?.stats.sigma?westernElectricViolations(current).length:null;
  return <dialog ref={dialog} className="batchAnalysisWorkspace" aria-labelledby="batch-analysis-title" onCancel={close} onClick={e=>{if(e.target===e.currentTarget)close()}}>
    <header className="bawHeader"><div><PopupBrand/><span className="bawOverline">BATCH INTELLIGENCE / ANALYSIS WORKSPACE</span><h2 id="batch-analysis-title">{batch.reference_id}</h2><p>{batch.supplier_name}<span> / </span>{batch.material_name}</p></div><div className="bawHeaderActions"><span className="bawStatus">{batch.status?.replace(/_/g," ")}</span><button type="button" aria-label="Close batch analysis" onClick={close}>×</button></div></header>
    <nav className="bawTabs" role="tablist" aria-label="Batch analysis sections">{[["overview","SPC / SQC overview"],["technical","Technical analysis"],["statistics","Statistical analysis"]].map(([id,label])=><button type="button" key={id} id={`baw-tab-${id}`} role="tab" aria-selected={tab===id} aria-controls="baw-panel" onClick={()=>setTab(id)}>{label}</button>)}</nav>
    <div ref={body} className="bawBody" id="baw-panel" role="tabpanel" aria-labelledby={`baw-tab-${tab}`}>
    <div className="bawContext"><span><b>{series.length}</b> numerical attributes</span><span><b>{batch.receipt_count}</b> matching receipts</span><span>Consolidation <b>{consolidation}</b></span><label>Baseline <select disabled={loading} value={baseline} onChange={e=>changeBaseline(e.target.value)}><option value="final">Last 30 · Final samples</option><option value="saved">Predictive Insights settings</option></select></label><span className="bawContextEnd">{signals==null?'Western Electric checks unavailable':signals+' Western Electric signals'}</span><button type="button" disabled={loading} onClick={refresh}>Refresh results</button></div>
    {loading?<div className="empty" role="status">Loading numerical analysis…</div>:!current?<div className="empty">No numerical test results are available for this population.</div>:<>
    <div className="bawToolbar"><label>Numerical attribute<select value={current.attribute_id} onChange={e=>setAttribute(e.target.value)}>{series.map((row:any)=><option key={row.attribute_id} value={row.attribute_id}>{row.code} · {row.name}</option>)}</select></label><span>{current.stats.count} historical observations · {current.uom||"No unit"}</span>{tab==="overview"&&<div className="bawViewSwitch"><button aria-pressed={control} onClick={()=>setControl(true)}>SPC / SQC</button><button aria-pressed={!control} onClick={()=>setControl(false)}>Trend</button></div>}</div>
    <div className="plotNotice" role="status">{current.selected?<><b>Selected batch · {current.selected.value} {current.uom}</b> · Approved{current.selected.is_final?' · Marked final':' · Not marked final'} · Excluded from baseline</>:<><b>Selected batch result pending.</b> No approved {current.name} result for the latest sample on {current.receipt}. Only historical observations are shown.</>}
    <BaselineNote series={current} mode={baseline}/>
    {!current.stats.sigma&&<div>{current.stats.count<current.baseline.minimum_samples?`Controls, Cpk and rule checks need at least ${current.baseline.minimum_samples} historical observations. There are ${current.stats.count}.`:'Controls, Cpk and rule checks require nonzero variation.'}</div>}</div>
    {tab==="overview"&&<><div className="bawMetrics">{[["Mean",fmt(current.stats.mean)],["Population sigma",fmt(current.stats.sigma)],["LCL / UCL",`${fmt(current.stats.lcl)} / ${fmt(current.stats.ucl)}`],["Cpk",fmt(current.stats.cpk)]].map(([label,value])=><article key={label}><span>{label}</span><strong>{value}</strong></article>)}</div><section className="bawChart"><div className="bawSectionTitle"><h3>{current.name}</h3><span>Hover or focus to inspect · Select a point for details</span></div><AnalysisTrendChart key={current.attribute_id} series={current} selectedReference={batch.reference_id} spc={control}/></section><ConstructionNote series={current} policy={consolidation}/></>}
    {tab==="technical"&&<><section className="bawTechnicalContext"><h3>Population & traceability</h3><dl><div><dt>Reference identity</dt><dd>{referenceFields.map((field:string)=>ANALYSIS_REFERENCE_OPTIONS.find((row)=>row[0]===field)?.[1]).join(" + ")}</dd></div><div><dt>Consolidation policy</dt><dd>{consolidation=== "MEAN"?"Mean result per reference":consolidation==="LATEST"?"Latest result per reference":"All results per reference"}</dd></div><div><dt>Scope</dt><dd>Same supplier, material, plant, SMS and store before the selected receipt.</dd></div></dl></section><div className="bawSectionTitle"><h3>Observation evidence</h3><div className="bawViewSwitch"><button aria-pressed={view==="CHART"} onClick={()=>setView("CHART")}>Chart</button><button aria-pressed={view==="TABLE"} onClick={()=>setView("TABLE")}>Table</button></div></div>{view==="TABLE"?<AnalysisObservationTable series={{...current,points:current.selected?[...current.points,current.selected]:current.points}} selectedReference={batch.reference_id}/>:<AnalysisTrendChart key={current.attribute_id} series={current} selectedReference={batch.reference_id} spc={false}/>}</>}
    {tab==="statistics"&&<><section className="bawStatSummary"><h3>Statistical summary</h3><div className="tablewrap"><FilterableTable><thead><tr><th>Attribute</th><th>n</th><th>Mean</th><th>Sigma</th><th>Minimum</th><th>Maximum</th><th>LCL</th><th>UCL</th><th>Cpk</th></tr></thead><tbody>{series.map((row:any)=><tr key={row.attribute_id}><td>{row.code} · {row.name}</td>{[row.stats.count,row.stats.mean,row.stats.sigma,row.stats.minimum,row.stats.maximum,row.stats.lcl,row.stats.ucl,row.stats.cpk].map((n:any,i:number)=><td key={i}>{fmt(n)}</td>)}</tr>)}</tbody></FilterableTable></div></section><details className="bawCalculation"><summary>Calculation method & interpretation</summary><p>Mean μ = Σx / n. Population sigma σ = √[Σ(x − μ)² / n]. Control limits = μ ± 3σ. Cpk is the minimum available specification distance divided by 3σ, using the selected receipt’s specification limits. Cpk is unavailable when sigma is zero or specification limits are absent.</p><p>Statistics use the eligible historical population and exclude the selected MID. Rule counts include every detected window and can overlap.</p></details>{current.stats.sigma>0&&<WesternElectricPanel series={[current]}/>}</>}
    </>}
    </div><footer className="bawFooter"><span>Read-only analysis · original test results preserved</span><button type="button" onClick={close}>Close workspace</button></footer>
  </dialog>;
}

function AnalysisPage({ materials, suppliers, notify, resample, userId }: any) {
  const [selectedLocations,setSelectedLocations]=useLocationSelection('analysis',userId,API);
  const [locations,setLocations]=useState<Location[]>([]),[locationsBusy,setLocationsBusy]=useState(true),[locationsError,setLocationsError]=useState(''),[locationAttempt,setLocationAttempt]=useState(0);
  useEffect(()=>{let active=true;setLocationsBusy(true);setLocationsError('');apiFetch(API+'/dashboard/locations').then(async r=>{if(!r.ok)throw Error('Unable to load locations');return r.json()}).then(rows=>{if(active)setLocations(rows)}).catch(e=>{if(active)setLocationsError(e.message)}).finally(()=>{if(active)setLocationsBusy(false)});return()=>{active=false}},[locationAttempt]);
  const [referenceFields, setReferenceFields] = useState(["material_identity"]),
    [consolidation, setConsolidation] = useState("ALL"),
    [filters, setFilters] = useState({ supplier_id: "", material_id: "", search: "" }),
    [selectedBatch, setSelectedBatch] = useState<any>(null),
    [detailSeries, setDetailSeries] = useState<any[]>([]),
    [baseline,setBaseline] = useState("final"),
    [detailLoading, setDetailLoading] = useState(false),
    [analysisMode, setAnalysisMode] = useState("TREND"),
    [contextMenu, setContextMenu] = useState<any>(null);
  const report=useAnalysisReport(API,apiFetch,referenceFields,selectedLocations,filters);
  const {data,loading,reload:loadAnalysis}=report;
  const gridRows=loading||report.error?[]:data.batches;
  const detailRequest=React.useRef(0);
  const openAnalysis = async (batch: any, mode: string, refresh = false, historyMode=baseline) => {
    const request=++detailRequest.current;
    setSelectedBatch(batch);
    setAnalysisMode(mode);
    setContextMenu(null);
    setDetailSeries([]);
    setDetailLoading(true);
    const params = new URLSearchParams({
      reference_fields: referenceFields.join(","), consolidation,
      target_receipt_id:batch.latest_receipt_id, selected_reference: batch.reference_id, include_series: "true", baseline:historyMode,
    });
    if(selectedLocations!==null)params.set("store_ids",selectedLocations.join(","));
    try {
      const response = await apiFetch(API + `/analysis/batches?${params}`);
      const body = await response.json();
      if (!response.ok) throw new Error(body.detail || "Unable to load analysis detail");
      if(request===detailRequest.current)setDetailSeries(body.series || []);
    } catch (error) {
      notify(error instanceof Error ? error.message : "Unable to load analysis detail");
    } finally {
      if(request===detailRequest.current)setDetailLoading(false);
    }
  };
  return (
    <>
      <section className="panel analysisHeader">
        <div className="panelTitle analysisSectionHeader">
          <div>
            <ReportHeading icon="layers">Reference Identity & Consolidation</ReportHeading>
            <p className="muted">Choose the receipt fields that identify a supplier batch before searching.</p>
          </div>
          <Badge>{loading||report.error?'—':data.counts.references?.toLocaleString()} REFERENCES</Badge>
        </div>
        <div className="analysisReferenceBar">
          <div className="referenceChecks">
            {ANALYSIS_REFERENCE_OPTIONS.map(([field, label]) => (
              <label className="check" key={field}>
                <input
                  type="checkbox"
                  checked={referenceFields.includes(field)}
                  onChange={(event) =>
                    setReferenceFields(
                      event.target.checked
                        ? [...referenceFields, field]
                        : referenceFields.length === 1
                          ? referenceFields
                          : referenceFields.filter((item) => item !== field),
                    )
                  }
                />
                {label}
              </label>
            ))}
          </div>
          <label className="analysisPolicy">
            Multiple batches for the same reference
            <select value={consolidation} onChange={(event) => setConsolidation(event.target.value)}>
              <option value="ALL">Consider all results</option>
              <option value="LATEST">Use latest result</option>
              <option value="MEAN">Use average mean value</option>
            </select>
          </label>
        </div>
      </section>
      <section className="panel">
        <div className="panelTitle analysisSectionHeader">
          <div>
            <ReportHeading icon="filter">Find a Batch</ReportHeading>
            <p className="muted">Search using supplier and receipt attributes. Click for trends; right-click for SPC/SQC.</p>
          </div>
          <button type="button" onClick={() => {report.clear();setFilters({ supplier_id: "", material_id: "", search: "" })}}>Clear</button>
        </div>
        <div className="analysisLocationFilter"><LocationTreeFilter locations={locations} selected={selectedLocations} disabled={locationsBusy||!!locationsError} onChange={ids=>{setSelectedBatch(null);setSelectedLocations(ids)}}/>{locationsError&&<p role="alert">{locationsError} <button onClick={()=>setLocationAttempt(n=>n+1)}>Retry locations</button></p>}</div>
        <AnalysisScope report={report}/>
        <div className="analysisFilters">
          <label>Supplier<select value={filters.supplier_id} onChange={(event) => setFilters({ ...filters, supplier_id: event.target.value })}><option value="">All suppliers</option>{suppliers.map((supplier: any) => <option key={supplier.id} value={supplier.id}>{supplier.supplier_code} · {supplier.supplier_name}</option>)}</select></label>
          <label>Material<select value={filters.material_id} onChange={(event) => setFilters({ ...filters, material_id: event.target.value })}><option value="">All materials</option>{materials.map((material: any) => <option key={material.id} value={material.id}>{material.material_code} · {material.material_name}</option>)}</select></label>
          <label>Receipt Attributes<input value={filters.search} placeholder="MID, batch, receipt, GRN, PO or vehicle" onChange={(event) => setFilters({ ...filters, search: event.target.value })} onKeyDown={(event) => event.key === "Enter" && loadAnalysis()} /></label>
          <button className="primary" type="button" onClick={loadAnalysis}>{loading ? "Searching…" : "Search Batches"}</button>
        </div>
      </section>
      <section className="panel">
        <div className="panelTitle analysisSectionHeader"><div><ReportHeading icon="list">Matching Batch References</ReportHeading><p className="muted">Grouped by {referenceFields.map((field) => ANALYSIS_REFERENCE_OPTIONS.find((item) => item[0] === field)?.[1]).join(" + ")} · {consolidation}</p></div></div>
        <ReferenceGrid report={report}>
        <div className="tablewrap">
          <FilterableTable className="analysisTable">
            <thead><tr><th>Reference ID</th><th>Latest Receipt</th><th>Supplier</th><th>Material</th><th>Receipt Matches</th><th>Numeric Attributes</th><th>Status</th><th>Sampling / Material ID</th></tr></thead>
            <tbody>{gridRows.map((batch: any) => (
              <tr key={batch.reference_id} onClick={() => openAnalysis(batch, "TREND")} onContextMenu={(event) => { event.preventDefault(); setContextMenu({ x: event.clientX, y: event.clientY, batch }); }}>
                <td className="link">{batch.reference_id}</td><td>{batch.latest_receipt_no}<br/><small>{new Date(batch.receipt_datetime).toLocaleString()}</small></td><td><b>{batch.supplier_code}</b><br/><small>{batch.supplier_name}</small></td><td><b>{batch.material_code}</b><br/><small>{batch.material_name}</small></td><td>{batch.receipt_count}</td><td>{batch.numeric_attributes}</td><td><Badge>{batch.status}</Badge></td><td><ResamplingCell row={{...batch,id:batch.latest_receipt_id}} resample={resample}/></td>
              </tr>
            ))}</tbody>
          </FilterableTable>
          {!report.error && !gridRows.length && <div className="empty">{loading ? "Loading batch references…" : "No batches match the selected grid filter."}</div>}
        </div>
        </ReferenceGrid>
      </section>
      {contextMenu && <div className="analysisContextMenu" style={{ left: contextMenu.x, top: contextMenu.y }}><button type="button" onClick={() => openAnalysis(contextMenu.batch, "SPC")}>Open SPC / SQC Analysis</button><button type="button" onClick={() => setContextMenu(null)}>Cancel</button></div>}
      {selectedBatch && <BatchAnalysisWorkspace baseline={baseline} changeBaseline={(value:string)=>{setBaseline(value);openAnalysis(selectedBatch,analysisMode,true,value)}} batch={selectedBatch} series={detailSeries} loading={detailLoading} consolidation={consolidation} referenceFields={referenceFields} close={()=>setSelectedBatch(null)} refresh={()=>openAnalysis(selectedBatch,analysisMode,true)}/>}

    </>
  );
}

const PERFORMANCE_STATES = [
  ["ACCEPTED", "Accepted"],
  ["ACCEPTED_WITH_DEVIATION", "Accepted with deviation"],
  ["REJECTED", "Rejected"],
  ["OTHER", "In process / other"],
];

function PerformanceBreakdown({ title, rows, display, onSupplierClick }: any) {
  const [page,setPage]=useState(1), pageCount=Math.max(1,Math.ceil(rows.length/7)), safePage=Math.min(page,pageCount), visibleRows=rows.slice((safePage-1)*7,safePage*7);
  useEffect(()=>setPage(1),[rows.length]);
  const metric = (value: number, total: number) => display === "PERCENT" ? `${total ? ((value / total) * 100).toFixed(1) : "0.0"}%` : value.toLocaleString();
  return <section className="panel performancePanel"><div className="panelTitle"><div><ReportHeading icon={title.startsWith("Supplier") ? "factory" : "layers"}>{title}</ReportHeading><p className="muted">Receipt quality-state distribution</p></div><Badge>{rows.length} GROUPS</Badge></div>
    <div className="performanceBars">{visibleRows.map((row: any) => <div className="performanceBarRow" key={row.id}><div className="performanceBarLabel">{onSupplierClick?<button type="button" className="samplingSupplierLink" onClick={()=>onSupplierClick(row)} title="Compare initial and latest sampling"><b>{row.code}</b><span>{row.name}</span><strong>{row.total.toLocaleString()}</strong></button>:<><b>{row.code}</b><span>{row.name}</span><strong>{row.total.toLocaleString()}</strong></>}</div><div className="performanceTrack">{PERFORMANCE_STATES.map(([state, label]) => row[state] ? <div key={state} className={`performanceSegment ${state.toLowerCase()}`} style={{width:`${(row[state] / row.total) * 100}%`}} title={`${label}: ${metric(row[state], row.total)}`}><span>{metric(row[state], row.total)}</span></div> : null)}</div></div>)}</div>
    {!rows.length && <div className="empty">No receipts match the selected filters.</div>}
    {rows.length>7&&<div className="dataGridPager"><button disabled={safePage===1} onClick={()=>setPage(safePage-1)}>Previous</button><span>Page <b>{safePage}</b> of <b>{pageCount}</b></span><button disabled={safePage===pageCount} onClick={()=>setPage(safePage+1)}>Next</button></div>}
  </section>;
}

type SamplingMatrixGroup = {id:string;code:string;name:string;total:number;resampled:number;counts:Record<string,Record<string,number>>;percentages:Record<string,Record<string,number|null>>;materials?:SamplingMatrixGroup[]};
function SamplingOutcomeMatrix({group}: {group:SamplingMatrixGroup}) {
  const states=PERFORMANCE_STATES.map(([key])=>key);
  const percent=(n:number)=>group.total?`${(n*100/group.total).toFixed(1)}%`:"—";
  const rowTotal=(i:string)=>states.reduce((sum,j)=>sum+(group.counts[i]?.[j]||0),0);
  const colTotal=(j:string)=>states.reduce((sum,i)=>sum+(group.counts[i]?.[j]||0),0);
  const tone=(i:string,j:string,n:number)=>!n?"zero":j==="OTHER"||i==="OTHER"?"pending":j==="ACCEPTED"?"good":j==="REJECTED"?"bad":"watch";
  return <><div className="samplingMatrixMeta"><span><b>{group.total.toLocaleString()}</b> distinct Material IDs</span><span><b>{percent(group.resampled)}</b> resampled</span></div><div className="samplingMatrixScroll"><FilterableTable className="samplingMatrixTable"><thead><tr><th rowSpan={2}>Initial sample outcome</th><th colSpan={states.length}>Latest sample outcome</th><th rowSpan={2}>Initial total</th></tr><tr>{PERFORMANCE_STATES.map(([key,label])=><th key={key}>{label}</th>)}</tr></thead><tbody>{PERFORMANCE_STATES.map(([i,label])=><tr key={i}><th scope="row">{label}</th>{states.map(j=>{const n=group.counts[i]?.[j]||0;return <td key={j} className={tone(i,j,n)} title={`${n.toLocaleString()} of ${group.total.toLocaleString()} Material IDs`} >{percent(n)}</td>})}<td className="samplingMatrixTotal">{percent(rowTotal(i))}</td></tr>)}<tr className="samplingMatrixTotal"><th scope="row">Latest total</th>{states.map(j=><td key={j}>{percent(colTotal(j))}</td>)}<td>{percent(group.total)}</td></tr></tbody></FilterableTable></div></>;
}
function SupplierSamplingMatrixDialog({rows,initialSupplier,loading,error,close}: {rows:SamplingMatrixGroup[];initialSupplier:string;loading:boolean;error:string;close:()=>void}) {
  const [expanded,setExpanded]=useState<string[]>([]);
  useEffect(()=>{const key=(e:KeyboardEvent)=>{if(e.key==="Escape")close()};window.addEventListener("keydown",key);return()=>window.removeEventListener("keydown",key)},[close]);
  return <div className="modalBackdrop" onClick={close}><section role="dialog" aria-modal="true" aria-label="Supplier sampling comparison" className="analysisModal samplingMatrixModal" onClick={event=>event.stopPropagation()}><div className="panelTitle"><div><PopupBrand/><ReportHeading icon="factory">Supplier Sampling Comparison</ReportHeading><p className="muted">Initial sampling (sequence 0) vs latest sampling (highest sequence)</p></div><button type="button" onClick={close} aria-label="Close sampling comparison">×</button></div><p className="muted samplingMatrixNote">Each cell is a percentage of distinct Material IDs in its card. Date filters select initial receipts; latest sequence is taken across all dates. No resampling = initial and latest are identical. In-process records remain in the denominator. Outcomes are receipt-level decisions, not individual laboratory results.</p>{loading?<div className="empty">Loading sampling comparison…</div>:error?<div className="message">{error}</div>:!rows.length?<div className="empty">No initial receipts match these filters.</div>:rows.filter(r=>!initialSupplier||r.id===initialSupplier).map(row=><section key={row.id} className="samplingSupplierCard"><button type="button" className="samplingSupplierHeader" aria-expanded={expanded.includes(row.id)} onClick={()=>setExpanded(old=>old.includes(row.id)?old.filter(id=>id!==row.id):[...old,row.id])}><BatchIcon name="factory"/><span><b>{row.code} · {row.name}</b><small>{expanded.includes(row.id)?"Hide":"Show"} material-level matrices</small></span><span aria-hidden="true">{expanded.includes(row.id)?"−":"+"}</span></button><SamplingOutcomeMatrix group={row}/>{expanded.includes(row.id)&&<div className="samplingMaterialCards">{(row.materials||[]).map(material=><section className="samplingMaterialCard" key={material.id}><ReportHeading icon="layers">{material.code} · {material.name}</ReportHeading><SamplingOutcomeMatrix group={material}/></section>)}</div>}</section>)}</section></div>;
}

function SupplierPerformanceReport({ materials, suppliers, scopeQuery }: any) {
  const [filters,setFilters]=useState({supplier:"",material:"",from:"",to:""}),
    [display,setDisplay]=useState("ABSOLUTE"),
    [data,setData]=useState<any>({summary:{total:0,ACCEPTED:0,ACCEPTED_WITH_DEVIATION:0,REJECTED:0,OTHER:0},by_supplier:[],by_material:[],attribute_contributors:[]}),
    [loading,setLoading]=useState(false),[error,setError]=useState(""),[drillState,setDrillState]=useState("REJECTED"),
    [trendAttribute,setTrendAttribute]=useState<any>(null),[trendSeries,setTrendSeries]=useState<any>(null),[trendLoading,setTrendLoading]=useState(false),[trendTab,setTrendTab]=useState("CHART");
  useEffect(()=>{let active=true;const controller=new AbortController();const params=new URLSearchParams(scopeQuery);if(filters.supplier)params.set("supplier_id",filters.supplier);if(filters.material)params.set("material_id",filters.material);if(filters.from)params.set("date_from",filters.from);if(filters.to)params.set("date_to",filters.to);setLoading(true);setError("");apiFetch(API+`/reports/supplier-performance?${params}`,{signal:controller.signal}).then(async response=>{const body=await response.json();if(!response.ok)throw new Error(body.detail||"Unable to load supplier performance");return body}).then(body=>{if(active)setData(body)}).catch(reason=>{if(active)setError(reason instanceof Error?reason.message:"Unable to load supplier performance")}).finally(()=>{if(active)setLoading(false)});return()=>{active=false;controller.abort()}},[filters.supplier,filters.material,filters.from,filters.to,scopeQuery]);
  const [samplingOpen,setSamplingOpen]=useState(false),[samplingSupplier,setSamplingSupplier]=useState(""),[samplingRows,setSamplingRows]=useState<SamplingMatrixGroup[]>([]),[samplingLoading,setSamplingLoading]=useState(false),[samplingError,setSamplingError]=useState("");
  const openSampling=(row?:any)=>{setSamplingSupplier(row?.id||"");setSamplingOpen(true);setSamplingLoading(true);setSamplingRows([]);setSamplingError("");};
  useEffect(()=>{if(!samplingOpen)return;let active=true;const controller=new AbortController();const params=new URLSearchParams(scopeQuery);if(samplingSupplier||filters.supplier)params.set("supplier_id",samplingSupplier||filters.supplier);if(filters.material)params.set("material_id",filters.material);if(filters.from)params.set("date_from",filters.from);if(filters.to)params.set("date_to",filters.to);setSamplingLoading(true);setSamplingError("");apiFetch(API+`/reports/supplier-performance/sampling-matrix?${params}`,{signal:controller.signal}).then(async response=>{const body=await response.json();if(!response.ok)throw new Error(body.detail||"Unable to load sampling matrix");return body}).then(body=>{if(active)setSamplingRows(body.suppliers||[])}).catch(reason=>{if(active)setSamplingError(reason instanceof Error?reason.message:"Unable to load sampling matrix")}).finally(()=>{if(active)setSamplingLoading(false)});return()=>{active=false;controller.abort()}},[samplingOpen,samplingSupplier,filters.supplier,filters.material,filters.from,filters.to,scopeQuery]);
  const summary=data.summary,total=summary.total||0;
  const value=(count:number)=>display==="PERCENT"?`${total?((count/total)*100).toFixed(1):"0.0"}%`:count.toLocaleString();
  const contributors=data.attribute_contributors.filter((row:any)=>row.quality_state===drillState);
  const openAttributeTrend=async(row:any)=>{setTrendAttribute(row);setTrendSeries(null);setTrendTab("CHART");setTrendLoading(true);const params=new URLSearchParams(scopeQuery);params.set("attribute_id",row.attribute_id);if(filters.supplier)params.set("supplier_id",filters.supplier);if(filters.material)params.set("material_id",filters.material);if(filters.from)params.set("date_from",filters.from);if(filters.to)params.set("date_to",filters.to);try{const response=await apiFetch(API+`/reports/supplier-performance/attribute-trend?${params}`);const body=await response.json();if(!response.ok)throw new Error(body.detail||"Unable to load attribute trend");setTrendSeries(body);}catch(reason){setError(reason instanceof Error?reason.message:"Unable to load attribute trend");setTrendAttribute(null);}finally{setTrendLoading(false)}};
  return <>
    <section className="panel supplierPerformanceHero"><div className="panelTitle"><div><span className="eyebrow">EXECUTIVE QUALITY INSIGHT</span><ReportHeading icon="chart">Supplier Performance</ReportHeading><p className="muted">Receipt quality outcomes by supplier, material and contributing exception attribute.</p></div><div className="metricSwitch" role="group" aria-label="Metric display"><button aria-pressed={display==="ABSOLUTE"} className={display==="ABSOLUTE"?"active":""} onClick={()=>setDisplay("ABSOLUTE")}>Absolute</button><button aria-pressed={display==="PERCENT"} className={display==="PERCENT"?"active":""} onClick={()=>setDisplay("PERCENT")}>Percentage</button></div></div>
      <div className="performanceFilters"><label>Supplier<select value={filters.supplier} onChange={event=>setFilters({...filters,supplier:event.target.value})}><option value="">All suppliers</option>{suppliers.map((row:any)=><option key={row.id} value={row.id}>{row.supplier_code} · {row.supplier_name}</option>)}</select></label><label>Material<select value={filters.material} onChange={event=>setFilters({...filters,material:event.target.value})}><option value="">All materials</option>{materials.map((row:any)=><option key={row.id} value={row.id}>{row.material_code} · {row.material_name}</option>)}</select></label><label>From<input type="date" value={filters.from} onChange={event=>setFilters({...filters,from:event.target.value})}/></label><label>To<input type="date" min={filters.from} value={filters.to} onChange={event=>setFilters({...filters,to:event.target.value})}/></label><button onClick={()=>setFilters({supplier:"",material:"",from:"",to:""})}>Clear</button></div>
    </section>
    {error&&<div className="message">{error}. Check that the backend service is running with the latest code.</div>}
    <div className="performanceKpis">{PERFORMANCE_STATES.map(([state,label])=><button key={state} className={`performanceKpi ${state.toLowerCase()} ${drillState===state?"selected":""}`} onClick={()=>state!=="OTHER"&&setDrillState(state)}><div className="design4MetricText"><span className="design4CardHeading"><BatchIcon name={performanceIcons[state] || "chart"}/><span>{label}</span></span><strong>{loading?"…":value(summary[state]||0)}</strong><small>{(summary[state]||0).toLocaleString()} of {total.toLocaleString()} receipts</small></div></button>)}</div>
    <div className="performanceLegend">{PERFORMANCE_STATES.map(([state,label])=><span key={state}><i className={state.toLowerCase()}/>{label}</span>)}</div>
    <div className="samplingCompareAction"><button type="button" onClick={()=>openSampling()}><BatchIcon name="factory"/> Initial vs Latest Sampling · All suppliers</button><span className="muted">Click a supplier value for its comparison matrix.</span></div><div className="performanceSplit"><PerformanceBreakdown title="Supplier-wise Performance" rows={data.by_supplier} display={display} onSupplierClick={openSampling}/><PerformanceBreakdown title="Material-wise Performance" rows={data.by_material} display={display}/></div>{samplingOpen&&<SupplierSamplingMatrixDialog key={samplingSupplier} rows={samplingRows} initialSupplier={samplingSupplier} loading={samplingLoading} error={samplingError} close={()=>setSamplingOpen(false)}/>}
    <section className="panel contributorPanel"><div className="panelTitle"><div><ReportHeading icon="alert">Exception Attribute Drill-down</ReportHeading><p className="muted">Failed attributes contributing to rejected or deviation-accepted receipts.</p></div><div className="metricSwitch" role="group" aria-label="Exception outcome"><button aria-pressed={drillState==="REJECTED"} className={drillState==="REJECTED"?"active":""} onClick={()=>setDrillState("REJECTED")}>Rejected</button><button aria-pressed={drillState==="ACCEPTED_WITH_DEVIATION"} className={drillState==="ACCEPTED_WITH_DEVIATION"?"active":""} onClick={()=>setDrillState("ACCEPTED_WITH_DEVIATION")}>Accepted with Deviation</button></div></div>
      <div className="contributorChart">{contributors.slice(0,12).map((row:any)=>{const max=Math.max(...contributors.map((item:any)=>item.receipt_count),1);return <div className="contributorRow" key={`${row.attribute_id}-${row.quality_state}`} onContextMenu={event=>{event.preventDefault();openAttributeTrend(row)}} title="Right-click for SPC / SQC trend"><span><b>{row.attribute_code}</b> · {row.attribute_name}</span><div><i style={{width:`${(row.receipt_count/max)*100}%`}}/><strong>{row.receipt_count}</strong></div></div>})}</div>
      <DataGrid rows={contributors} searchText={(row)=>`${row.attribute_code} ${row.attribute_name} ${row.quality_state}`} sortOptions={[["Attribute",(row)=>row.attribute_name],["Affected receipts",(row)=>row.receipt_count],["Failed results",(row)=>row.failed_result_count]]} exportName={`supplier-performance-${drillState.toLowerCase()}`}>
      {(gridRows)=><div className="tablewrap"><FilterableTable><thead><tr><th>Attribute</th><th>Quality State</th><th>Affected Receipts</th><th>Failed Results</th><th>Share of Outcome</th></tr></thead><tbody>{gridRows.map((row:any)=><tr key={`${row.attribute_id}-${row.quality_state}`} onContextMenu={event=>{event.preventDefault();openAttributeTrend(row)}} title="Right-click for SPC / SQC trend"><td><b>{row.attribute_code}</b><br/><small>{row.attribute_name}</small></td><td><Badge>{row.quality_state}</Badge></td><td>{row.receipt_count}</td><td>{row.failed_result_count}</td><td>{(summary[drillState]||0)?((row.receipt_count/summary[drillState])*100).toFixed(1):"0.0"}%</td></tr>)}</tbody></FilterableTable>{!gridRows.length&&<div className="empty">No failed attributes contributed to this outcome in the selected period.</div>}</div>}
      </DataGrid>
    </section>
    {trendAttribute&&<div className="modalBackdrop" onClick={()=>setTrendAttribute(null)}><div className="analysisModal performanceTrendModal" onClick={event=>event.stopPropagation()}><div className="panelTitle"><div><PopupBrand/><span className="eyebrow">SUPPLIER PERFORMANCE · SPC / SQC</span><ReportHeading icon="chart">{trendAttribute.attribute_code} · {trendAttribute.attribute_name}</ReportHeading><p className="muted">Filtered supplier, material and receipt-date population</p></div><button onClick={()=>setTrendAttribute(null)}>×</button></div>{trendLoading?<div className="empty">Loading SPC / SQC trend…</div>:trendSeries?.points?.length?<><div className="configTabs performanceTrendTabs"><button className={trendTab==="CHART"?"active":""} onClick={()=>setTrendTab("CHART")}>SPC / SQC Chart</button><button className={trendTab==="WESTERN"?"active":""} onClick={()=>setTrendTab("WESTERN")}>Western Electric Rules</button></div>{trendTab==="WESTERN"?<WesternElectricPanel series={[trendSeries]}/>:<section className="analysisChartCard"><div className="analysisChartTitle"><div><ReportHeading icon="chart" level={3}>{trendSeries.code} · {trendSeries.name}</ReportHeading><small>{trendSeries.stats.count} observations · {trendSeries.uom||"No UOM"}</small></div><SpcMetricTiles stats={trendSeries.stats}/></div><AnalysisTrendChart series={trendSeries} selectedReference="" spc={true}/></section>}</>:<div className="empty">No numerical results are available for this attribute.</div>}</div></div>}
  </>;
}

function ReportPage({section,...props}:any){
 if(section==='resampling-workload')return <ResamplingWorkload userId={props.userId} api={API} fetcher={apiFetch}/>;
 if(section==='worklist')return <WorklistReport userId={props.userId} api={API} fetcher={apiFetch}/>;
 if(section==='daily')return <DailyReport userId={props.userId} api={API} fetcher={apiFetch}/>;
 if(section==='elements')return <ElementReports userId={props.userId} api={API} fetcher={apiFetch}/>;
 if(section==='calendar')return <MidCalendarReport userId={props.userId} api={API} fetcher={apiFetch}/>;
 if(section==='ilog')return <ILog userId={props.userId} api={API} fetcher={apiFetch}/>;
 if(section==='self-service')return <SelfServiceReporting api={API} fetcher={apiFetch} error={props.selfServiceError}/>;
 return <AppReportPage key={section} section={section} {...props}/>;
}
function AppReportPage({section,...props}:any){
 const scope=useReportScope('report-'+section,props.userId,API,apiFetch);
 return <>{scope.controls}{section==='sample'?<MaterialQualityReport {...props} scopeQuery={scope.query}/>:section==='supplier'?<SupplierPerformanceReport scopeQuery={scope.query} materials={props.materials} suppliers={props.suppliers}/>:section==='tat-summary'?<TatSummaryReport scopeQuery={scope.query} userId={props.userId} api={API} fetcher={apiFetch} materials={props.materials} suppliers={props.suppliers} openReceipt={props.openReceipt}/>:<TatReport scopeQuery={scope.query} userId={props.userId} api={API} fetcher={apiFetch} materials={props.materials} suppliers={props.suppliers} openReceipt={props.openReceipt}/>}</>;
}

function MaterialQualityReport({ openReceipt, materials, suppliers, resample, scopeQuery }: any) {
  const [rows, setRows] = useState<any[]>([]);
  const [loading, setLoading] = useState(false);
  const [filters, setFilters] = useState({
    material: "",
    supplier: "",
    status: "",
    from: "",
    to: "",
    search: "",
  });
  useEffect(() => {
    let active=true;const controller=new AbortController();
    const params = new URLSearchParams(scopeQuery);params.set("limit","1000");
    if (filters.material) params.set("material_id", filters.material);
    if (filters.supplier) params.set("supplier_id", filters.supplier);
    if (filters.status) params.set("status", filters.status);
    if (filters.from) params.set("date_from", filters.from);
    if (filters.to) params.set("date_to", filters.to);
    if (filters.search.trim()) params.set("search", filters.search.trim());
    setLoading(true);
    apiFetch(API + `/reports/material-quality-register?${params}`,{signal:controller.signal})
      .then((r) => r.json())
      .then(body=>{if(active)setRows(Array.isArray(body)?body:[])})
      .catch(()=>{if(active)setRows([])})
      .finally(() => {if(active)setLoading(false)});
    return()=>{active=false;controller.abort()};
  }, [filters.material, filters.supplier, filters.status, filters.from, filters.to, filters.search, scopeQuery]);
  return (
    <>
      <section className="panel reportFilters">
        <div className="panelTitle">
          <div>
            <ReportHeading icon="filter">Report Filters</ReportHeading>
            <p className="muted">
              Filter receipt transactions without changing the underlying
              register.
            </p>
          </div>
          <button
            onClick={() =>
              setFilters({
                material: "",
                supplier: "",
                status: "",
                from: "",
                to: "",
                search: "",
              })
            }
          >
            Clear Filters
          </button>
        </div>
        <div className="reportFilterGrid">
          <label>
            Material
            <select
              value={filters.material}
              onChange={(e) =>
                setFilters({ ...filters, material: e.target.value })
              }
            >
              <option value="">All materials</option>
              {materials.map((x: any) => (
                <option key={x.id} value={x.id}>
                  {x.material_code} · {x.material_name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Supplier
            <select
              value={filters.supplier}
              onChange={(e) =>
                setFilters({ ...filters, supplier: e.target.value })
              }
            >
              <option value="">All suppliers</option>
              {suppliers.map((x: any) => (
                <option key={x.id} value={x.id}>
                  {x.supplier_code} · {x.supplier_name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Quality Status
            <select
              value={filters.status}
              onChange={(e) =>
                setFilters({ ...filters, status: e.target.value })
              }
            >
              <option value="">All statuses</option>
              {["DRAFT","PENDING_SAMPLING","SAMPLING_IN_PROGRESS","SAMPLE_SENT_TO_LAB","LAB_IN_PROGRESS","RESULTS_AVAILABLE","UNDER_REVIEW","ACCEPTED","ACCEPTED_WITH_DEVIATION","REJECTED","ON_HOLD"].map((x) => <option key={x} value={x}>{x}</option>)}
            </select>
          </label>
          <label>
            From Date
            <input
              type="date"
              value={filters.from}
              onChange={(e) => setFilters({ ...filters, from: e.target.value })}
            />
          </label>
          <label>
            To Date
            <input
              type="date"
              min={filters.from}
              value={filters.to}
              onChange={(e) => setFilters({ ...filters, to: e.target.value })}
            />
          </label>
          <label>
            Search
            <input
              placeholder="Receipt, batch or PO"
              value={filters.search}
              onChange={(e) =>
                setFilters({ ...filters, search: e.target.value })
              }
            />
          </label>
        </div>
      </section>
      <section className="panel">
        <div className="panelTitle">
          <div>
            <ReportHeading icon="clipboard">Material Quality Register</ReportHeading>
            <p className="muted">
              {loading ? "Loading filtered transactions…" : `${rows.length} matching receipt transactions${rows.length === 1000 ? " (first 1,000)" : ""}`}
            </p>
          </div>
        </div>
        <DataGrid rows={rows} searchText={(row) => `${row.receipt_no} ${row.material_code} ${row.material_name} ${row.supplier_code} ${row.supplier_name} ${row.supplier_batch_no} ${row.internal_batch_no} ${row.po_no} ${row.grn_no || ""} ${row.inspection_status} ${row.release_state} ${row.material_identity||""} ${row.resample_sequence??0}`} sortOptions={[["Receipt date", (row) => row.receipt_datetime], ["Material", (row) => row.material_name], ["Supplier", (row) => row.supplier_name], ["Quantity", (row) => Number(row.quantity)], ["Quality status", (row) => row.inspection_status]]} initialPageSize={25}>
        {(gridRows) =>
        <div className="tablewrap">
          <FilterableTable>
            <thead>
              <tr>
                <th>Receipt / Date</th>
                <th>Material</th>
                <th>Supplier</th>
                <th>Supplier Batch</th>
                <th>Internal Batch / PO / GRN</th>
                <th>Location</th>
                <th>Specification</th>
                <th>Quantity</th>
                <th>Exception</th>
                <th>Quality Status</th>
                <th>Release</th>
                <th>Sampling / Material ID</th>
              </tr>
            </thead>
            <tbody>
              {gridRows.map((row) => (
                <tr key={row.id} onClick={() => openReceipt(row.id)}>
                  <td className="link">
                    {row.receipt_no}
                    <br />
                    <small>
                      {new Date(row.receipt_datetime).toLocaleString()}
                    </small>
                  </td>
                  <td>
                    <b>{row.material_code}</b>
                    <br />
                    <small>{row.material_name}</small>
                  </td>
                  <td>
                    <b>{row.supplier_code}</b>
                    <br />
                    <small>{row.supplier_name}</small>
                  </td>
                  <td>{row.supplier_batch_no}</td>
                  <td>
                    {row.internal_batch_no}
                    <br />
                    <small>PO {row.po_no}</small>
                    <br />
                    <small>GRN {row.grn_no || "—"}</small>
                  </td>
                  <td>
                    {row.plant}
                    <br />
                    <small>
                      {row.sms} · {row.store}
                    </small>
                  </td>
                  <td>
                    <Badge>{row.specification_version}</Badge>
                  </td>
                  <td>
                    {row.quantity} {row.uom}
                  </td>
                  <td className="exceptionCell">
                    {row.exceptions.length ? (
                      row.exceptions.map((item: any) => (
                        <div
                          className="exceptionItem"
                          key={`${item.sample_no}-${item.attribute_code}`}
                        >
                          <b>{item.attribute_code}</b> · {item.attribute_name}
                          <span>
                            Value:{" "}
                            <strong>
                              {item.observed_value} {item.uom || ""}
                            </strong>
                          </span>
                          <span>
                            Aim: {item.aim_value ?? "—"} {item.uom || ""}
                          </span>
                          <span>
                            Range: {item.lsl ?? "—"} to {item.usl ?? "—"}{" "}
                            {item.uom || ""}
                          </span>
                        </div>
                      ))
                    ) : (
                      <span className="noException">No exception</span>
                    )}
                  </td>
                  <td>
                    <Badge>{row.inspection_status}</Badge>
                  </td>
                  <td>
                    <Badge>{row.release_state}</Badge>
                  </td>
                  <td><ResamplingCell row={row} resample={resample}/></td>
                </tr>
              ))}
            </tbody>
          </FilterableTable>
          {!gridRows.length && (
            <div className="empty">
              No receipt transactions match the selected filters.
            </div>
          )}
        </div>
        }
        </DataGrid>
      </section>
    </>
  );
}

function FormattedAttentionReport({ data, resample }: any) {
  const titles: AnyObj = {
    R01: "Executive Attention Summary",
    R02: "Supplier Attention Report",
    R03: "Ferro Alloy Attention Report",
    R04: "Attribute Trend & Rule Evidence",
    R05: "Batch/Test Consolidation Audit",
  };
  const rows = data.rows || [];
  return (
    <div className="formattedReport">
      <div className="reportHeader design4ReportHeader">
        <div>
          <span className="eyebrow">FAIQMS ATTENTION ENGINE · {data.report_code}</span>
          <ReportHeading icon={attentionReportIcons[data.report_code] || "file"}>{titles[data.report_code]}</ReportHeading>
        </div>
      </div>
      <ReportTiles>
        <BatchInfoTile label="Generated" value={new Date(data.generated_at).toLocaleString()} icon="calendar"/>
        <BatchInfoTile label="Config Version" value={data.config.version} icon="layers"/>
        <BatchInfoTile label="Test Policy" value={data.config.test_selection_mode} icon="clipboard"/>
        <BatchInfoTile label="Reference Key" value={data.config.reference_fields.join(" + ")} icon="tag"/>
      </ReportTiles>
      <DataGrid rows={rows} searchText={(row) => `${row.material_code || ""} ${row.material_name || ""} ${row.supplier_code || ""} ${row.supplier_name || ""} ${row.attribute_code || ""} ${row.attribute_name || ""} ${row.reference_id || ""} ${row.rule_code || ""} ${row.severity || ""} ${row.status || ""}`} sortOptions={[["Event time", (row) => row.event_time || ""], ["Severity", (row) => row.severity || ""], ["Material", (row) => row.material_name || ""], ["Supplier", (row) => row.supplier_name || ""], ["Attribute", (row) => row.attribute_name || ""]]} initialPageSize={25}>
      {(gridRows) =>
      <div className="tablewrap">
        <FilterableTable>
          <thead>
            <tr>
              {data.report_code === "R01" && (
                <>
                  <th>Severity</th>
                  <th>Material</th>
                  <th>Supplier</th>
                  <th>Attribute</th>
                  <th>Rule / Reason</th>
                  <th>Status</th>
                </>
              )}
              {data.report_code === "R02" && (
                <>
                  <th>Supplier</th>
                  <th>Material</th>
                  <th>Attribute</th>
                  <th>Severity</th>
                  <th>Reference</th>
                  <th>Rule / Reason</th>
                </>
              )}
              {data.report_code === "R03" && (
                <>
                  <th>Material</th>
                  <th>Attribute</th>
                  <th>Supplier</th>
                  <th>Severity</th>
                  <th>Current Value</th>
                  <th>Specification</th>
                  <th>Rule</th>
                </>
              )}
              {data.report_code === "R04" && (
                <>
                  <th>Time</th>
                  <th>Supplier / Material / Attribute</th>
                  <th>Reference</th>
                  <th>Result</th>
                  <th>Specification</th>
                  <th>Baseline</th>
                  <th>Rule Evidence</th>
                </>
              )}
              {data.report_code === "R05" && (
                <>
                  <th>Reference</th>
                  <th>Receipt</th>
                  <th>Sample</th>
                  <th>Test Result</th>
                  <th>Policy</th>
                  <th>Decision / Evidence</th>
                </>
              )}
              <th>Sampling / Material ID</th>
            </tr>
          </thead>
          <tbody>
            {gridRows.map((row: any) => (
              <tr key={row.id}>
                {data.report_code === "R01" && (
                  <>
                    <td>
                      <Badge>{row.severity}</Badge>
                    </td>
                    <td>
                      {row.material_code} · {row.material_name}
                    </td>
                    <td>
                      {row.supplier_code} · {row.supplier_name}
                    </td>
                    <td>
                      {row.attribute_code} · {row.attribute_name}
                    </td>
                    <td>
                      <b>{row.rule_code}</b>
                      <br />
                      <small>{row.message}</small>
                    </td>
                    <td>{row.status}</td>
                  </>
                )}
                {data.report_code === "R02" && (
                  <>
                    <td>
                      <b>{row.supplier_code}</b>
                      <br />
                      <small>{row.supplier_name}</small>
                    </td>
                    <td>
                      {row.material_code} · {row.material_name}
                    </td>
                    <td>
                      {row.attribute_code} · {row.attribute_name}
                    </td>
                    <td>
                      <Badge>{row.severity}</Badge>
                    </td>
                    <td>{row.reference_id}</td>
                    <td>
                      <b>{row.rule_code}</b>
                      <br />
                      <small>{row.message}</small>
                    </td>
                  </>
                )}
                {data.report_code === "R03" && (
                  <>
                    <td>
                      <b>{row.material_code}</b>
                      <br />
                      <small>{row.material_name}</small>
                    </td>
                    <td>
                      {row.attribute_code} · {row.attribute_name}
                    </td>
                    <td>{row.supplier_name}</td>
                    <td>
                      <Badge>{row.severity}</Badge>
                    </td>
                    <td>{row.observed_value}</td>
                    <td>
                      {row.lsl ?? "—"} to {row.usl ?? row.target_value ?? "—"}
                    </td>
                    <td>{row.rule_code}</td>
                  </>
                )}
                {data.report_code === "R04" && (
                  <>
                    <td>{new Date(row.event_time).toLocaleString()}</td>
                    <td>
                      {row.supplier_name}
                      <br />
                      {row.material_name}
                      <br />
                      <b>{row.attribute_name}</b>
                    </td>
                    <td>{row.reference_id}</td>
                    <td>{row.observed_value}</td>
                    <td>
                      {row.lsl ?? "—"} / {row.usl ?? row.target_value ?? "—"}
                    </td>
                    <td>
                      N={row.baseline_n ?? 0}
                      <br />
                      {row.baseline_mean ?? "Insufficient data"}
                      {row.baseline_sigma != null
                        ? ` ± ${row.baseline_sigma}`
                        : ""}
                    </td>
                    <td>
                      <b>{row.rule_code}</b>
                      <br />
                      <small>{row.message}</small>
                    </td>
                  </>
                )}
                {data.report_code === "R05" && (
                  <>
                    <td>{row.reference_id}</td>
                    <td>{row.receipt_id}</td>
                    <td>{row.sample_id}</td>
                    <td>{row.test_result_id}</td>
                    <td>{row.evidence.test_selection_mode}</td>
                    <td>
                      USED
                      <br />
                      <small>
                        {row.evidence.source_result_ids?.join(", ")}
                      </small>
                    </td>
                  </>
                )}
                <td><ResamplingCell row={{...row,id:row.receipt_id}} resample={resample}/></td>
              </tr>
            ))}
          </tbody>
        </FilterableTable>
        {!gridRows.length && (
          <div className="empty">
            No attention events are available for this report.
          </div>
        )}
      </div>
      }
      </DataGrid>
      <div className="reportFooter">
        System-generated attention; disposition remains governed by the quality
        process.
      </div>
    </div>
  );
}

function AttentionPage({ notify, resample }: any) {
  const [severityRow, setSeverityRow] = useState<any>(null);
  const [view, setView] = useState("material");
  const [area, setArea] = useState("cockpit");
  const [summary, setSummary] = useState<any[]>([]);
  const [events, setEvents] = useState<any[]>([]);
  const [config, setConfig] = useState<any>(null);
  const [profiler, setProfiler] = useState<any[]>([]);
  const [selectedEvent, setSelectedEvent] = useState<any>(null);
  const [reportData, setReportData] = useState<any>(null);
  const [evaluating, setEvaluating] = useState(false);
  const get = async (path: string) => (await apiFetch(API + path)).json();
  const load = async () => {
    await Promise.all([
      get(`/attention/summary?view=${view}`).then(setSummary),
      get("/attention/events").then(setEvents),
      get("/attention/config").then(setConfig),
    ]);
  };
  useEffect(() => {
    load();
  }, [view]);
  useEffect(() => {
    if (area !== "config") return;
    const controller = new AbortController();
    apiFetch(API + "/attention/reference-profiler", {signal:controller.signal})
      .then(async response => {
        if (!response.ok) throw Error();
        const data = await response.json();
        if (!controller.signal.aborted) setProfiler(data);
      })
      .catch(() => { if (!controller.signal.aborted) notify("Unable to load the reference profiler."); });
    return () => controller.abort();
  }, [area,notify]);
  const evaluate = async () => {
    setEvaluating(true);
    notify("Attention rule evaluation is running. The large demo dataset may take several seconds.");
    try {
      const r = await apiFetch(API + "/attention/evaluate", { method: "POST" });
      const d = await r.json();
      notify(r.ok ? `Attention evaluation complete: ${d.observations_used.toLocaleString()} observations, ${d.events_created.toLocaleString()} new events.` : d.detail || "Evaluation failed");
      if (r.ok) await load();
    } catch {
      notify("Attention evaluation could not reach the backend service.");
    } finally {
      setEvaluating(false);
    }
  };
  const saveConfig = async () => {
    const r = await apiFetch(API + "/attention/config", {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ...config,
        reason: "Configuration updated in UI",
      }),
    });
    notify(
      r.ok
        ? "Attention configuration version saved."
        : "Unable to save configuration",
    );
    if (r.ok) load();
  };
  const acknowledge = async (id: string) => {
    await apiFetch(API + `/attention/events/${id}/acknowledge`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ acknowledged_by: "Quality User" }),
    });
    setSelectedEvent(null);
    load();
  };
  const openReport = async (code: string) => {
    setReportData(await get(`/attention/reports/${code}`));
  };
  return (
    <>
      <div className="configTabs attentionTabs">
        {[
          ["cockpit", "Cockpit"],
          ["events", "Event Register"],
          ["reports", "Reports R01-R05"],
          ["config", "Configuration"],
        ].map(([key, label]) => (
          <button
            className={area === key ? "active" : ""}
            onClick={() => setArea(key)}
            key={key}
          >
            {label}
          </button>
        ))}
      </div>
      {area === "cockpit" && (
        <>
          <section className="hero attentionHero">
            <div>
              <span className="eyebrow">EXPLAINABLE QUALITY ATTENTION</span>
              <ReportHeading icon="alert">What needs attention now?</ReportHeading>
              <p>
                Advisory signals supplement - and never replace - specification
                evaluation and disposition.
              </p>
            </div>
            <button className="primary" onClick={evaluate} disabled={evaluating}>
              {evaluating ? "Evaluating Rules…" : "Run Evaluation"}
            </button>
          </section>
          <div className="perspectiveSwitch">
            <button
              className={view === "material" ? "active" : ""}
              onClick={() => setView("material")}
            >
              Material perspective
            </button>
            <button
              className={view === "supplier" ? "active" : ""}
              onClick={() => setView("supplier")}
            >
              Supplier perspective
            </button>
          </div>
          <section className="cards attentionCards">
            {["CRITICAL", "HIGH", "MEDIUM", "WATCH"].map((level) => (
              <div
                className={`card severityCard ${level.toLowerCase()}`}
                key={level}
              >
                <div className="design4MetricText"><small className="design4CardHeading"><BatchIcon name={level === "WATCH" ? "chart" : level === "MEDIUM" ? "clock" : "alert"}/><span>{level}</span></small>
                <strong>
                  {
                    events.filter(
                      (e) => e.severity === level && e.status === "OPEN",
                    ).length
                  }
                </strong></div>
              </div>
            ))}
          </section>
          <section className="panel">
            <ReportHeading icon={view === "material" ? "layers" : "factory"}>
              {view === "material" ? "FA → Attribute → Supplier" : "Supplier → FA → Attribute"}
            </ReportHeading>
            <DataGrid rows={summary} searchText={(row) => `${row.code} ${row.name} ${row.severity} ${row.reason}`} sortOptions={[[view === "material" ? "Material" : "Supplier", (row) => row.name], ["Severity", (row) => row.severity], ["Open events", (row) => row.open_events], ["Latest event", (row) => row.latest_event]]}>
            {(gridRows) =>
            <div className="tablewrap">
              <FilterableTable>
                <thead>
                  <tr>
                    <th>{view === "material" ? "Material" : "Supplier"}</th>
                    <th>Severity</th>
                    <th>Open Events</th>
                    <th>Attributes</th>
                    <th>{view === "material" ? "Suppliers" : "Materials"}</th>
                    <th>Latest Reason</th>
                    <th>Since</th>
                  </tr>
                </thead>
                <tbody>
                  {gridRows.map((row) => (
                    <tr key={row.id}>
                      <td>
                        <b>{row.code}</b>
                        <br />
                        <small>{row.name}</small>
                      </td>
                      <td>
                        <button type="button" onClick={() => setSeverityRow(row)} aria-label={`Explain ${row.severity} severity for ${row.code}`} title="View chart, evidence and severity calculation"><Badge>{row.severity}</Badge></button>
                      </td>
                      <td>{row.open_events}</td>
                      <td>{row.attributes}</td>
                      <td>{row.counterparties}</td>
                      <td>{row.reason}</td>
                      <td>{new Date(row.latest_event).toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </FilterableTable>
              {!gridRows.length && (
                <div className="empty">
                  No attention events. Run the engine after approved or
                  submitted laboratory results are available.
                </div>
              )}
            </div>
            }
            </DataGrid>
          </section>
        </>
      )}
      {area === "events" && (
        <section className="panel">
          <ReportHeading icon="list">Attention Event Register</ReportHeading>
          <p className="muted">
            Every signal retains its rule, source lineage, specification and
            configuration version. The latest 500 matching events are shown for responsive review.
          </p>
          <DataGrid rows={events} searchText={(event) => `${event.material_code} ${event.attribute_code} ${event.attribute_name} ${event.supplier_name} ${event.reference_id} ${event.rule_code} ${event.severity} ${event.status}`} sortOptions={[["Time", (event) => event.event_time], ["Material", (event) => event.material_code], ["Supplier", (event) => event.supplier_name], ["Severity", (event) => event.severity], ["Status", (event) => event.status]]} initialPageSize={25}>
          {(gridRows) =>
          <div className="tablewrap">
            <FilterableTable>
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Material</th>
                  <th>Attribute</th>
                  <th>Supplier</th>
                  <th>Reference</th>
                  <th>Rule</th>
                  <th>Severity</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {gridRows.map((event) => (
                  <tr key={event.id} onClick={() => setSelectedEvent(event)}>
                    <td>{new Date(event.event_time).toLocaleString()}</td>
                    <td>{event.material_code}</td>
                    <td>
                      {event.attribute_code} · {event.attribute_name}
                    </td>
                    <td>{event.supplier_name}</td>
                    <td>{event.reference_id}</td>
                    <td>{event.rule_code}</td>
                    <td>
                      <Badge>{event.severity}</Badge>
                    </td>
                    <td>{event.status}</td>
                  </tr>
                ))}
              </tbody>
            </FilterableTable>
          </div>
          }
          </DataGrid>
        </section>
      )}
      {severityRow && <AttentionSeverityHelp row={severityRow} close={() => setSeverityRow(null)}/>}
      {selectedEvent && (
        <div className="modalBackdrop">
          <div className="specModal">
            <div className="panelTitle">
              <div><PopupBrand/>
                <ReportHeading icon="alert">{selectedEvent.rule_code} · {selectedEvent.severity}</ReportHeading>
                <p className="muted">{selectedEvent.message}</p>
              </div>
              <button onClick={() => setSelectedEvent(null)}>×</button>
            </div>
            <ReportTiles>
              <BatchInfoTile label="Reference" value={selectedEvent.reference_id} icon="tag"/>
              <BatchInfoTile label="Observed" value={selectedEvent.observed_value} icon="flask"/>
              <BatchInfoTile label="Specification" value={`${selectedEvent.lsl ?? "—"} / ${selectedEvent.usl ?? selectedEvent.target_value ?? "—"}`} icon="shield"/>
              <BatchInfoTile label="Baseline" value={`N=${selectedEvent.baseline_n ?? 0} · ${selectedEvent.baseline_mean ?? "Insufficient"}`} icon="chart"/>
            </ReportTiles>
            <pre className="evidenceJson">
              {JSON.stringify(selectedEvent.evidence, null, 2)}
            </pre>
            <div className="actions">
              <button onClick={() => setSelectedEvent(null)}>Close</button>
              {selectedEvent.status === "OPEN" && (
                <button
                  className="primary"
                  onClick={() => acknowledge(selectedEvent.id)}
                >
                  Acknowledge
                </button>
              )}
            </div>
          </div>
        </div>
      )}
      {area === "reports" && (
        <section className="panel">
          <ReportHeading icon="list">Operational Reports</ReportHeading>
          <p className="muted">
            The same event population reconciles across all report perspectives.
          </p>
          <div className="reportGrid">
            {[
              ["R01", "Executive Attention Summary"],
              ["R02", "Supplier Attention Report"],
              ["R03", "Ferro Alloy Attention Report"],
              ["R04", "Attribute Trend & Rule Evidence"],
              ["R05", "Batch/Test Consolidation Audit"],
            ].map(([code, name]) => (
              <button
                className="reportCard"
                key={code}
                onClick={() => openReport(code)}
              >
                <b className="design4CardHeading"><BatchIcon name={attentionReportIcons[code] || "file"}/><span>{name}</span></b>
                <Badge>{code}</Badge>
                <span>Open formatted report →</span>
              </button>
            ))}
          </div>
          {reportData && <FormattedAttentionReport data={reportData} resample={resample} />}
        </section>
      )}
      {area === "config" && config && (
        <>
          <section className="panel">
            <div className="panelTitle">
              <div>
                <h2>
                  Engine Configuration <small>Version {config.version}</small>
                </h2>
                <p className="muted">
                  Configuration changes are versioned and do not reinterpret
                  historical events.
                </p>
              </div>
              <button className="primary" onClick={saveConfig}>
                Save New Config Version
              </button>
            </div>
            <div className="formgrid">
              <label>
                Test Selection Mode
                <select
                  value={config.test_selection_mode}
                  onChange={(e) =>
                    setConfig({
                      ...config,
                      test_selection_mode: e.target.value,
                    })
                  }
                >
                  <option>LATEST_PER_REFERENCE</option>
                  <option>ALL_TESTS</option>
                  <option>FIRST_PER_REFERENCE</option>
                  <option>AGGREGATE_PER_REFERENCE</option>
                </select>
              </label>
              <label>
                Numeric Aggregator
                <select
                  value={config.numeric_aggregate_method}
                  onChange={(e) =>
                    setConfig({
                      ...config,
                      numeric_aggregate_method: e.target.value,
                    })
                  }
                >
                  <option>MEAN</option>
                  <option>MEDIAN</option>
                  <option>MIN</option>
                  <option>MAX</option>
                </select>
              </label>
              <label>
                Baseline Window
                <input
                  type="number"
                  value={config.baseline_window_n}
                  onChange={(e) =>
                    setConfig({
                      ...config,
                      baseline_window_n: Number(e.target.value),
                    })
                  }
                />
              </label>
              <label>
                Minimum Stable Baseline
                <input
                  type="number"
                  value={config.min_baseline_n}
                  onChange={(e) =>
                    setConfig({
                      ...config,
                      min_baseline_n: Number(e.target.value),
                    })
                  }
                />
              </label>
              <label>
                Near-Spec Margin (%)
                <input
                  type="number"
                  value={config.near_spec_margin_value}
                  onChange={(e) =>
                    setConfig({
                      ...config,
                      near_spec_margin_value: Number(e.target.value),
                    })
                  }
                />
              </label>
              <label className="check">
                <input
                  type="checkbox"
                  checked={config.enabled}
                  onChange={(e) =>
                    setConfig({ ...config, enabled: e.target.checked })
                  }
                />{" "}
                Engine enabled
              </label>
            </div>
            <h3>Enabled Rules</h3>
            <div className="ruleChecks">
              {Object.entries(config.rules).map(([rule, enabled]) => (
                <label className="check" key={rule}>
                  <input
                    type="checkbox"
                    checked={Boolean(enabled)}
                    onChange={(e) =>
                      setConfig({
                        ...config,
                        rules: { ...config.rules, [rule]: e.target.checked },
                      })
                    }
                  />
                  {rule}
                </label>
              ))}
            </div>
          </section>
          <section className="panel">
            <h2>Reference Identity Profiler</h2>
            <p className="muted">
              Default: supplier + material + supplier batch; fallback internal
              batch, then receipt number.
            </p>
            <DataGrid rows={profiler} searchText={(row) => `${row.field} ${row.examples.join(" ")}`} sortOptions={[["Field", (row) => row.field], ["Populated", (row) => row.populated_percent], ["Distinct", (row) => row.distinct], ["Duplicates", (row) => row.duplicate_records]]}>
            {(gridRows) => <div className="tablewrap">
            <FilterableTable>
              <thead>
                <tr>
                  <th>Eligible Field</th>
                  <th>Populated</th>
                  <th>Distinct</th>
                  <th>Duplicates</th>
                  <th>Max / Reference</th>
                  <th>Examples</th>
                </tr>
              </thead>
              <tbody>
                {gridRows.map((row) => (
                  <tr key={row.field}>
                    <td>
                      <label className="check">
                        <input
                          type="checkbox"
                          checked={config.reference_fields.includes(row.field)}
                          onChange={(e) =>
                            setConfig({
                              ...config,
                              reference_fields: e.target.checked
                                ? [...config.reference_fields, row.field]
                                : config.reference_fields.filter(
                                    (field: string) => field !== row.field,
                                  ),
                            })
                          }
                        />
                        <b>{row.field}</b>
                      </label>
                    </td>
                    <td>{row.populated_percent}%</td>
                    <td>{row.distinct}</td>
                    <td>{row.duplicate_records}</td>
                    <td>{row.max_records_per_reference}</td>
                    <td>{row.examples.join(", ") || "—"}</td>
                  </tr>
                ))}
              </tbody>
            </FilterableTable>
            </div>}
            </DataGrid>
          </section>
        </>
      )}
    </>
  );
}
function ResamplingCell({row,resample,showIdentity=true}:any){
  return <div className="resamplingCell"><span className="samplingSequence">{row.resample_sequence>0?`Resampling ${row.resample_sequence}`:"Initial · 0"}</span>{showIdentity&&<small title={row.material_identity}>{row.material_identity||"—"}</small>}{row.can_resample===true&&resample&&<button type="button" onClick={e=>{e.stopPropagation();resample(row.id)}}>Resampling</button>}</div>;
}
function ReceiptTable({
  rows,
  open,
  resample,
  remoteSearch,
  overview,
  emptyText = "No incoming receipts match the grid filter.",
}: {
  rows: any[];
  overview?: string;
  remoteSearch?: (input:RequestInfo|URL,init?:RequestInit)=>Promise<Response>;
  open: (id: string) => void;
  resample?: (id:string)=>void;
  emptyText?: string;
}) {
  const [searchQuery,setSearchQuery]=useState(''),[searchRows,setSearchRows]=useState<any[]|null>(null),[searchBusy,setSearchBusy]=useState(false),[searchError,setSearchError]=useState('');
  useEffect(()=>{if(!remoteSearch||(!searchQuery.trim()&&(!overview||overview==='total'))){setSearchRows(null);setSearchBusy(false);setSearchError('');return}let active=true;setSearchBusy(true);setSearchError('');setSearchRows([]);const timer=setTimeout(()=>{remoteSearch(API+'/receipts?search='+encodeURIComponent(searchQuery.trim())+(overview?'&overview='+encodeURIComponent(overview):'')).then(async response=>{if(!response.ok)throw new Error('Unable to search receipts');return response.json()}).then(body=>{if(active)setSearchRows(body)}).catch(error=>{if(active)setSearchError(error.message)}).finally(()=>{if(active)setSearchBusy(false)})},250);return()=>{active=false;clearTimeout(timer)}},[searchQuery,remoteSearch,overview]);
  return (
    <DataGrid
      onSearchChange={remoteSearch?setSearchQuery:undefined}
      initialSort={3}
      initialDirection={remoteSearch?'desc':'asc'}
      rows={searchRows??rows}
      searchText={(r) => `${r.receipt_no} ${r.sample_numbers?.join(" ") || ""} ${r.material.material_code} ${r.material.material_name} ${r.supplier.supplier_name} ${r.supplier_batch_no} ${r.inspection_status} ${r.release_state} ${r.material_identity||""} ${r.resample_sequence??0}`}
      sortOptions={[
        ["MID", (r) => r.material_identity || ""],
        ["Receipt", (r) => r.receipt_no],
        ["Sample ID", (r) => r.sample_numbers?.join(", ") || ""],
        ["Receipt date", (r) => r.receipt_datetime || ""],
        ["Material", (r) => r.material.material_name],
        ["Supplier", (r) => r.supplier.supplier_name],
        ["Quantity", (r) => Number(r.quantity)],
        ["Quality status", (r) => r.inspection_status],
      ]}
    >
      {(gridRows) => <div className="tablewrap">
      <FilterableTable>
        <thead>
          <tr>
            <th title="Material ID">MID</th>
            <th>Receipt</th>
            <th>Sample ID</th>
            <th>Material</th>
            <th>Supplier</th>
            <th>Supplier Batch</th>
            <th>Spec Version</th>
            <th>Qty</th>
            <th>Quality Status</th>
            <th>Release</th>
            <th>Sampling</th>
          </tr>
        </thead>
        <tbody>
          {gridRows.map((r) => (
            <tr key={r.id} onClick={() => open(r.id)}>
              <td style={{minWidth:"18ch",maxWidth:"22ch",overflowWrap:"anywhere"}}>{r.material_identity || "—"}</td>
              <td className="link">{r.receipt_no}</td>
              <td>{r.sample_numbers?.join(", ") || "—"}</td>
              <td>
                <b>{r.material.material_code}</b>
                <br />
                <small>{r.material.material_name}</small>
              </td>
              <td>{r.supplier.supplier_name}</td>
              <td>{r.supplier_batch_no}</td>
              <td>
                <Badge>{r.specification_version}</Badge>
              </td>
              <td>
                {r.quantity} {r.uom}
              </td>
              <td>
                <Badge>{r.inspection_status}</Badge>
              </td>
              <td>
                <Badge>{r.release_state}</Badge>
              </td>
              <td><ResamplingCell showIdentity={false} row={r} resample={resample}/></td>
            </tr>
          ))}
        </tbody>
      </FilterableTable>
      {!gridRows.length && <div className="empty">{searchBusy?'Searching receipt register…':searchError||emptyText}</div>}
    </div>}
    </DataGrid>
  );
}
function ConfigPage({ notify }: any) {
  const [section, setSection] = useState("locations"),
    [mats, setMats] = useState<any[]>([]),
    [sups, setSups] = useState<any[]>([]),
    [locPlants, setLocPlants] = useState<any[]>([]),
    [smsRows, setSmsRows] = useState<any[]>([]),
    [storeRows, setStoreRows] = useState<any[]>([]),
    [groups, setGroups] = useState<any[]>([]),
    [attrs, setAttrs] = useState<any[]>([]),
    [specs, setSpecs] = useState<any[]>([]),
    [specLogs, setSpecLogs] = useState<any[]>([]);
  const [demoLoading, setDemoLoading] = useState(false);
  const [demoMode, setDemoMode] = useState<"complete" | "large" | null>(null);
  const [demoStatus, setDemoStatus] = useState<any>(null);
  const [demoStatusError, setDemoStatusError] = useState(false);
  const refreshDemoStatus = async () => {
    try {
      const response = await apiFetch(API + "/config/demo-status");
      if (!response.ok) throw new Error("Status unavailable");
      setDemoStatus(await response.json()); setDemoStatusError(false);
    } catch { setDemoStatusError(true); }
  };
  useEffect(() => { if (section === "data") void refreshDemoStatus(); }, [section]);
  const [mat, setMat] = useState({
    material_code: "",
    material_name: "",
    material_description: "",
    base_uom: "MT",
    batch_managed: true,
    active: true,
  });
  const [sup, setSup] = useState({
    supplier_code: "",
    supplier_name: "",
    active: true,
  });
  const [group, setGroup] = useState({
    group_code: "",
    group_name: "",
    description: "",
    active: true,
  });
  const [plant, setPlant] = useState({
    plant_code: "",
    plant_name: "",
    active: true,
  });
  const [sms, setSms] = useState({
    plant_id: "",
    sms_code: "",
    sms_name: "",
    active: true,
  });
  const [store, setStore] = useState({
    sms_id: "",
    store_code: "",
    store_name: "",
    active: true,
  });
  const emptyAttr = {
    group_id: "",
    attribute_code: "",
    attribute_name: "",
    uom: "%",
    data_type: "NUMERIC",
    precision_scale: 3,
    test_method: "",
    category_options: "",
    active: true,
  };
  const [attr, setAttr] = useState<any>(emptyAttr);
  const [spec, setSpec] = useState<any>({
    material_id: "",
    version: "V1",
    status: "",
    effective_from: "",
    effective_to: "",
    attributes: [],
  });
  const [specGroupId, setSpecGroupId] = useState("");
  const [specGroupNotice, setSpecGroupNotice] = useState("");
  const [newSpecOpen, setNewSpecOpen] = useState(false),
    [newSpecMaterialId, setNewSpecMaterialId] = useState(""),
    [latestSpec, setLatestSpec] = useState<any>(null);
  const get = async (p: string) => (await apiFetch(API + p)).json();
  const reload = async () => {
    await Promise.all([
      get("/config/materials").then(setMats),
      get("/config/suppliers").then(setSups),
      get("/config/plants").then(setLocPlants),
      get("/config/sms-locations").then(setSmsRows),
      get("/config/store-locations").then(setStoreRows),
      get("/config/attribute-groups").then(setGroups),
      get("/config/quality-attributes").then(setAttrs),
      get("/config/specifications").then(setSpecs),
      get("/config/specification-version-logs").then(setSpecLogs),
    ]);
  };
  useEffect(() => {
    reload();
  }, []);
  const post = async (path: string, body: any) => {
    const r = await apiFetch(API + path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const d = await r.json();
    if (!r.ok) {
      notify(d.detail || "Save failed");
      return false;
    }
    notify("Master data saved successfully.");
    await reload();
    return true;
  };
  const resetMasters = async () => {
    const confirmed = window.confirm(
      "Reset all master data?\n\nPlant locations, materials, suppliers, quality attributes and specification sheets will be cleared from configuration and new transactions. Existing receipt and quality transactions will remain unchanged. This action cannot be undone from the UI.",
    );
    if (!confirmed) return;
    const response = await apiFetch(API + "/config/reset-masters", {
      method: "POST",
    });
    const data = await response.json();
    if (!response.ok) {
      notify(data.detail || "Master reset failed");
      return;
    }
    setSpec({
      material_id: "",
      version: "V1",
      status: "",
      effective_from: "",
      effective_to: "",
      attributes: [],
    });
    setSpecGroupId("");
    notify(data.message);
    await reload();
  };
  const resetApp = async () => {
    const confirmed = window.confirm(
      "Reset the entire application?\n\nThis permanently deletes ALL master data, specifications, receipts, samples, quality results, dispositions, attention events, configuration and audit history. This cannot be undone.",
    );
    if (!confirmed) return;
    const response = await apiFetch(API + "/config/reset-app", { method: "POST" });
    const data = await response.json();
    if (!response.ok) {
      notify(data.detail || "Application reset failed");
      return;
    }
    setSpec({ material_id: "", version: "V1", status: "", effective_from: "", effective_to: "", attributes: [] });
    setSpecGroupId("");
    notify(data.message);
    await refreshDemoStatus();
    await reload();
  };
  const loadDemoMasters = async () => {
    if (!window.confirm("Load illustrative ferro-alloy master data?\n\nMatching masters will be reused (or restored if archived). Conflicting configuration will not be overwritten. Existing receipts and quality history will be preserved. These chemistry limits are for demonstration only.")) return;
    setDemoLoading(true);
    try {
      const response = await apiFetch(API + "/config/load-demo-masters", { method: "POST" });
      const data = await response.json();
      if (!response.ok) {
        notify(data.detail || "Demo master data load failed");
        return;
      }
      notify(`${data.message} ${data.plants} plants, ${data.sms_locations} SMS, ${data.stores} stores, ${data.materials} materials, ${data.suppliers} suppliers, ${data.quality_attributes} elements and ${data.specifications} specifications ready.`);
      await reload();
    } catch {
      notify("Unable to load demo master data. Check the connection and retry.");
    } finally {
      setDemoLoading(false);
    }
  };
  const loadDemo = async (mode: "complete" | "large") => {
    const count = mode === "complete" ? "1,000" : "50,100";
    const confirmed = window.confirm(
      `Load the ${mode === "complete" ? "complete" : "large"} ferroalloy demonstration dataset?\n\nThis REPLACES current operational masters, specifications, receipts, samples, results and related audit/evaluation data in the active database. It creates plants, SMS, stores, suppliers, ferroalloy materials, chemical elements, illustrative material-specific specifications and ${count} original MRs plus linked resamples. User accounts and groups are retained. Use only a dedicated demo database.`,
    );
    if (!confirmed || demoLoading) return;
    setDemoMode(mode);
    setDemoLoading(true);
    try {
      const endpoint = mode === "complete" ? "/config/load-demo-complete" : "/config/load-demo";
      const response = await apiFetch(API + endpoint, { method: "POST" });
      const data = await response.json();
      if (!response.ok) {
        notify(data.detail || "Demo data generation failed");
        return;
      }
      setSpec({ material_id: "", version: "V1", status: "", effective_from: "", effective_to: "", attributes: [] });
      setSpecGroupId("");
      await refreshDemoStatus();
      notify(`${data.message} ${data.plants} plants, ${data.sms_locations} SMS, ${data.stores} stores, ${data.materials} materials, ${data.suppliers} suppliers, ${data.quality_attributes} elements, ${data.specifications} specifications, ${data.samples.toLocaleString()} samples and ${data.test_results.toLocaleString()} results created.`);
      await reload();
    } catch {
      notify("Unable to finish the demo load request or refresh. Check the last successful load and database before retrying.");
    } finally {
      setDemoLoading(false);
      setDemoMode(null);
    }
  };
  const selectSpecGroup = (groupId: string) => {
    setSpecGroupId(groupId);
    setSpecGroupNotice("");
    if (!groupId) return;
    const groupName =
      groups.find((g) => g.id === groupId)?.group_name || "Selected group";
    const available = attrs.filter((a) => a.active && a.group_id === groupId);
    if (!available.length) {
      setSpecGroupNotice(`No attributes are available in ${groupName}.`);
      return;
    }
    const existing = new Set(spec.attributes.map((a: any) => a.attribute_id));
    const additions = available
      .filter((a) => !existing.has(a.id))
      .map((a: any, i: number) => ({
        group_id: groupId,
        attribute_id: a.id,
        mandatory: true,
        lsl: "",
        aim_value: "",
        usl: "",
        target_value: "",
        display_sequence: spec.attributes.length + i + 1,
      }));
    setSpecGroupNotice(
      additions.length
        ? `${additions.length} attribute${additions.length === 1 ? "" : "s"} loaded from ${groupName}.`
        : `All attributes from ${groupName} are already added.`,
    );
    if (additions.length) {
      setSpec({ ...spec, attributes: [...spec.attributes, ...additions] });
      setSpecGroupId("");
    }
  };
  const loadSpecification = (materialId: string) => {
    const scoped = specs
      .filter((s) => s.material_id === materialId)
      .sort(
        (a, b) =>
          new Date(b.created_at).getTime() - new Date(a.created_at).getTime(),
      );
    const latest = scoped[0];
    const nextVersion = `V${scoped.length + 1}`;
    setSpec({
      ...spec,
      material_id: materialId,
      version: nextVersion,
      attributes: latest
        ? latest.attributes.map((a: any, i: number) => ({
            group_id:
              attrs.find((x) => x.id === a.attribute_id)?.group_id || "",
            attribute_id: a.attribute_id,
            mandatory: a.mandatory,
            lsl: a.lsl ?? "",
            aim_value: a.aim_value ?? "",
            usl: a.usl ?? "",
            target_value: a.target_value ?? "",
            display_sequence: i + 1,
          }))
        : [],
    });
    setSpecGroupId("");
    setSpecGroupNotice(
      latest
        ? `${latest.version} loaded. Modify its attributes and save to create ${nextVersion}.`
        : `No existing specification. Configure attributes to create ${nextVersion}.`,
    );
  };
  const saveSpec = async (e: any) => {
    e.preventDefault();
    const body = {
      material_id: spec.material_id,
      attributes: spec.attributes.map((a: any, i: number) => ({
        ...a,
        lsl: a.lsl === "" ? null : Number(a.lsl),
        aim_value: a.aim_value === "" ? null : Number(a.aim_value),
        usl: a.usl === "" ? null : Number(a.usl),
        target_value: a.target_value || null,
        display_sequence: i + 1,
      })),
    };
    if (await post("/config/specifications", body)) {
      setSpec({
        material_id: "",
        version: "V1",
        status: "",
        effective_from: "",
        effective_to: "",
        attributes: [],
      });
      setSpecGroupId("");
    }
  };
  const visibleAttrs = attr.group_id
    ? attrs.filter((a) => a.group_id === attr.group_id)
    : [];
  const chooseNewSpecMaterial = async (materialId: string) => {
    setNewSpecMaterialId(materialId);
    setLatestSpec(null);
    if (!materialId) return;
    const r = await apiFetch(API + `/config/specifications/latest/${materialId}`);
    const d = await r.json();
    if (!r.ok) {
      notify(d.detail || "Unable to find latest specification");
      return;
    }
    setLatestSpec(d);
  };
  const closeNewSpec = () => {
    setNewSpecOpen(false);
    setNewSpecMaterialId("");
    setLatestSpec(null);
  };
  const isSpecSheet = section === "specs";
  return (
    <>
      <div className="configTabs configPrimaryTabs">
        <button
          className={!isSpecSheet&&section!=="workflow"&&section!=="database"&&section!=="deployment" ? "active" : ""}
          onClick={() => setSection("locations")}
        >
          Masters
        </button>
        <button
          className={isSpecSheet ? "active" : ""}
          onClick={() => setSection("specs")}
        >
          Quality Spec Sheet
        </button>
        <button className={section==="workflow"?"active":""} onClick={()=>setSection("workflow")}>Workflow Configuration</button>
        <button className={section==="database"?"active":""} onClick={()=>setSection("database")}>Database Configuration</button>
        <button className={section==="deployment"?"active":""} onClick={()=>setSection("deployment")}>Docker Deployment</button>
      </div>
      {newSpecOpen && (
        <div className="modalBackdrop">
          <div className="specModal">
            <div className="panelTitle">
              <div><PopupBrand/>
                <h2>New Specification Version</h2>
                <p className="muted">
                  Select a material to review its latest approved specification.
                </p>
              </div>
              <button type="button" onClick={closeNewSpec}>
                ×
              </button>
            </div>
            <label>
              Material
              <select
                value={newSpecMaterialId}
                onChange={(e) => chooseNewSpecMaterial(e.target.value)}
              >
                <option value="">Select material</option>
                {mats
                  .filter((m) => m.active)
                  .map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.material_code} · {m.material_name}
                    </option>
                  ))}
              </select>
            </label>
            {latestSpec && (
              <>
                <div className="versionSummary">
                  <span>
                    Latest Version<b>{latestSpec.version}</b>
                  </span>
                  <span>
                    New Version<b>{latestSpec.next_version}</b>
                  </span>
                  <span>
                    Status<b>DRAFT</b>
                  </span>
                  <span>
                    Validity
                    <b>
                      {new Date(latestSpec.effective_from).toLocaleDateString()}{" "}
                      – {new Date(latestSpec.effective_to).toLocaleDateString()}
                    </b>
                  </span>
                </div>
                <DataGrid rows={latestSpec.attributes} searchText={(a) => `${a.code} ${a.name} ${a.data_type} ${a.uom || ""}`} sortOptions={[["Attribute", (a) => a.name], ["Code", (a) => a.code], ["Type", (a) => a.data_type]]}>
                {(gridRows) =>
                <div className="tablewrap">
                  <FilterableTable>
                    <thead>
                      <tr>
                        <th>Attribute</th>
                        <th>Type</th>
                        <th>Minimum</th>
                        <th>Aim / Required</th>
                        <th>Maximum</th>
                        <th>Mandatory</th>
                      </tr>
                    </thead>
                    <tbody>
                      {gridRows.map((a: any) => (
                        <tr key={a.code}>
                          <td>
                            <b>{a.code}</b> · {a.name}
                          </td>
                          <td>{a.data_type}</td>
                          <td>{a.lsl ?? "—"}</td>
                          <td>{a.aim_value ?? a.target_value ?? "—"}</td>
                          <td>{a.usl ?? "—"}</td>
                          <td>{a.mandatory ? "Yes" : "No"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </FilterableTable>
                </div>
                }
                </DataGrid>
                <p className="confirmText">
                  Create version <b>{latestSpec.next_version}</b> as an
                  unapproved draft?
                </p>
                <div className="actions">
                  <button type="button" onClick={closeNewSpec}>
                    Cancel
                  </button>
                  <button
                    type="button"
                    className="primary"
                    onClick={async () => {
                      if (
                        await post(
                          `/config/specifications/${latestSpec.id}/new-version`,
                          {},
                        )
                      )
                        closeNewSpec();
                    }}
                  >
                    Confirm New Version
                  </button>
                </div>
              </>
            )}
          </div>
        </div>
      )}
      {section==="deployment"?<DeploymentTopology api={API} fetcher={apiFetch}/>:section==="database"?<DatabaseConfiguration api={API} fetcher={apiFetch}/>:section==="workflow"?<WorkflowConfiguration api={API} fetcher={apiFetch}/>:<div className={isSpecSheet ? "configContent" : "configMasterLayout"}>
        {!isSpecSheet && (
          <nav className="masterSidebar">
            <div className="masterSidebarTitle">Master Data</div>
            {[
              ["locations", "Plant"],
              ["materials", "Material"],
              ["suppliers", "Supplier"],
              ["attributes", "Quality Attributes"],
              ["data", "Data Management"],
            ].map(([k, l]) => (
              <button
                key={k}
                className={section === k ? "active" : ""}
                onClick={() => setSection(k)}
              >
                {l}
              </button>
            ))}
          </nav>
        )}
        <div className="configSection">
          {section === "data" && (
            <section className="panel dataManagementPanel">
              <div className="panelTitle"><div><span className="eyebrow">CONTROLLED ADMINISTRATION</span><h2>Application Data Management</h2><p className="muted">Run high-impact maintenance operations from one controlled workspace. User accounts and access groups are preserved by these operations.</p></div><Badge>ADMIN ONLY</Badge></div>
              <div className="dataManagementGrid">
                <article className="dataActionCard masterDataAction"><div className="dataActionIcon">M</div><div><h3>Reset Master Data</h3><p>Archives current plants, SMS/store locations, materials, suppliers, quality attributes and specifications.</p><ul><li>Receipt and laboratory transactions remain intact</li><li>Historical transaction references remain available</li><li>New transactions require fresh master configuration</li></ul></div><button type="button" className="dangerAction" disabled={demoLoading} onClick={resetMasters}>Reset Master Data</button></article>
                <article className="dataActionCard demoDataAction"><div className="dataActionIcon">M</div><div><h3>Load Demo Master Data</h3><p>Set up ferro-alloy masters and illustrative chemistry specifications without generating transactions.</p><ul><li>2 plants, 3 SMS and 3 ferro-alloy stores</li><li>8 ferro-alloy grades, 12 suppliers and 10 elements</li><li>Grade-specific LSL, aim and USL in weight %</li><li>Existing transactions preserved; conflicting masters are not overwritten</li></ul></div><button type="button" className="primary" disabled={demoLoading} onClick={loadDemoMasters}>Load Demo Master Data</button></article>
                <article className="dataActionCard demoDataAction"><div className="dataActionIcon">D</div><div><h3>Load Ferroalloy Demo Data</h3><p>Replaces operational data with a complete demonstration environment. Use a dedicated demo database.</p><ul><li>2 plants, 3 SMS and 3 ferroalloy stores</li><li>8 ferroalloy materials, 12 suppliers, 10 chemical elements and 8 approved illustrative specifications</li><li>1,000 original MRs (complete demo) or 50,100 original MRs (large volume test)</li><li>Linked resamples, final samples, dispositions and audit history</li></ul>
                  <dl className="demoLoadMetadata">
                    <div><dt>Last successful load</dt><dd>{demoStatusError ? "Unable to load status" : !demoStatus ? "Loading…" : demoStatus.last_loaded_at ? new Date(demoStatus.last_loaded_at).toLocaleString() : "No recorded load"}</dd></div>
                    <div><dt>{demoStatus?.loaded_database ? "Database used" : "Active database"}</dt><dd>{demoStatus ? (demoStatus.loaded_database || demoStatus.active_database).database : "—"}</dd></div>
                    {demoStatus && <div><dt>Server</dt><dd>{(demoStatus.loaded_database || demoStatus.active_database).host || "Local"}{(demoStatus.loaded_database || demoStatus.active_database).port ? `:${(demoStatus.loaded_database || demoStatus.active_database).port}` : ""}</dd></div>}
                  </dl></div><button type="button" className="primary" disabled={demoLoading} onClick={() => loadDemo("complete")}>{demoMode === "complete" ? "Generating Complete Demo Data…" : "Load Complete Demo Dataset"}</button><button type="button" disabled={demoLoading} onClick={() => loadDemo("large")}>{demoMode === "large" ? "Generating Large Demo Data…" : "Load Large Demo Data (50,100 MRs)"}</button></article>
                <SupersetDemo api={API} fetcher={apiFetch} busy={demoLoading} onBusy={setDemoLoading}/><article className="dataActionCard resetAppAction"><div className="dataActionIcon">!</div><div><h3>Reset Entire Application</h3><p>Permanently removes all operational master, transaction, quality, attention and audit data.</p><ul><li>User accounts and permissions are preserved</li><li>All receipt and result history is deleted</li><li>This operation cannot be undone</li></ul></div><button type="button" className="dangerAction" disabled={demoLoading} onClick={resetApp}>Reset Entire App</button></article>
              </div>
              <div className="dataSafetyNote"><b>Safety control</b><span>Every action requires confirmation immediately before execution. Demo generation and full reset are mutually locked while processing.</span></div>
            </section>
          )}
          {section === "locations" && (
            <>
              <section className="panel">
                <h2>Plant Master</h2>
                <form
                  className="inlineForm locationForm"
                  onSubmit={async (e) => {
                    e.preventDefault();
                    if (await post("/config/plants", plant))
                      setPlant({
                        plant_code: "",
                        plant_name: "",
                        active: true,
                      });
                  }}
                >
                  <label>
                    Plant Code
                    <input
                      required
                      value={plant.plant_code}
                      onChange={(e) =>
                        setPlant({ ...plant, plant_code: e.target.value })
                      }
                    />
                  </label>
                  <label>
                    Plant Name
                    <input
                      required
                      value={plant.plant_name}
                      onChange={(e) =>
                        setPlant({ ...plant, plant_name: e.target.value })
                      }
                    />
                  </label>
                  <button className="primary">Add Plant</button>
                </form>
                <DataGrid rows={locPlants} searchText={(x) => `${x.plant_code} ${x.plant_name} ${x.active ? "active" : "inactive"}`} sortOptions={[["Plant code", (x) => x.plant_code], ["Plant name", (x) => x.plant_name], ["Status", (x) => x.active ? 0 : 1]]}>
                {(gridRows) => <div className="tablewrap">
                <FilterableTable>
                  <thead>
                    <tr>
                      <th>Plant Code</th>
                      <th>Plant Name</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {gridRows.map((x) => (
                      <tr key={x.id}>
                        <td>
                          <b>{x.plant_code}</b>
                        </td>
                        <td>{x.plant_name}</td>
                        <td>
                          <Badge>{x.active ? "ACTIVE" : "INACTIVE"}</Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </FilterableTable>
                </div>}
                </DataGrid>
              </section>
              <section className="panel">
                <h2>SMS Locations</h2>
                <p className="muted">
                  Map one or more Steel Melting Shop locations to a plant.
                </p>
                <form
                  className="inlineForm locationForm"
                  onSubmit={async (e) => {
                    e.preventDefault();
                    if (await post("/config/sms-locations", sms))
                      setSms({
                        plant_id: "",
                        sms_code: "",
                        sms_name: "",
                        active: true,
                      });
                  }}
                >
                  <label>
                    Plant
                    <select
                      required
                      value={sms.plant_id}
                      onChange={(e) =>
                        setSms({ ...sms, plant_id: e.target.value })
                      }
                    >
                      <option value="">Select plant</option>
                      {locPlants
                        .filter((x) => x.active)
                        .map((x) => (
                          <option key={x.id} value={x.id}>
                            {x.plant_code} · {x.plant_name}
                          </option>
                        ))}
                    </select>
                  </label>
                  <label>
                    SMS Code
                    <input
                      required
                      value={sms.sms_code}
                      onChange={(e) =>
                        setSms({ ...sms, sms_code: e.target.value })
                      }
                    />
                  </label>
                  <label>
                    SMS Name
                    <input
                      required
                      value={sms.sms_name}
                      onChange={(e) =>
                        setSms({ ...sms, sms_name: e.target.value })
                      }
                    />
                  </label>
                  <button className="primary">Add SMS</button>
                </form>
                <DataGrid rows={smsRows} searchText={(x) => `${x.plant_code} ${x.plant_name} ${x.sms_code} ${x.sms_name}`} sortOptions={[["SMS code", (x) => x.sms_code], ["SMS name", (x) => x.sms_name], ["Plant", (x) => x.plant_name]]}>
                {(gridRows) => <div className="tablewrap">
                <FilterableTable>
                  <thead>
                    <tr>
                      <th>Plant</th>
                      <th>SMS Code</th>
                      <th>SMS Name</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {gridRows.map((x) => (
                      <tr key={x.id}>
                        <td>
                          {x.plant_code} · {x.plant_name}
                        </td>
                        <td>
                          <b>{x.sms_code}</b>
                        </td>
                        <td>{x.sms_name}</td>
                        <td>
                          <Badge>{x.active ? "ACTIVE" : "INACTIVE"}</Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </FilterableTable>
                </div>}
                </DataGrid>
              </section>
              <section className="panel">
                <h2>Store Locations</h2>
                <p className="muted">
                  Map one or more store locations to an SMS.
                </p>
                <form
                  className="inlineForm locationForm"
                  onSubmit={async (e) => {
                    e.preventDefault();
                    if (await post("/config/store-locations", store))
                      setStore({
                        sms_id: "",
                        store_code: "",
                        store_name: "",
                        active: true,
                      });
                  }}
                >
                  <label>
                    SMS Location
                    <select
                      required
                      value={store.sms_id}
                      onChange={(e) =>
                        setStore({ ...store, sms_id: e.target.value })
                      }
                    >
                      <option value="">Select SMS</option>
                      {smsRows
                        .filter((x) => x.active)
                        .map((x) => (
                          <option key={x.id} value={x.id}>
                            {x.plant_code} · {x.sms_code} · {x.sms_name}
                          </option>
                        ))}
                    </select>
                  </label>
                  <label>
                    Store Code
                    <input
                      required
                      value={store.store_code}
                      onChange={(e) =>
                        setStore({ ...store, store_code: e.target.value })
                      }
                    />
                  </label>
                  <label>
                    Store Name
                    <input
                      required
                      value={store.store_name}
                      onChange={(e) =>
                        setStore({ ...store, store_name: e.target.value })
                      }
                    />
                  </label>
                  <button className="primary">Add Store</button>
                </form>
                <DataGrid rows={storeRows} searchText={(x) => `${x.plant_code} ${x.sms_code} ${x.sms_name} ${x.store_code} ${x.store_name}`} sortOptions={[["Store code", (x) => x.store_code], ["Store name", (x) => x.store_name], ["SMS", (x) => x.sms_name], ["Plant", (x) => x.plant_code]]}>
                {(gridRows) => <div className="tablewrap">
                <FilterableTable>
                  <thead>
                    <tr>
                      <th>Plant</th>
                      <th>SMS</th>
                      <th>Store Code</th>
                      <th>Store Name</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {gridRows.map((x) => (
                      <tr key={x.id}>
                        <td>{x.plant_code}</td>
                        <td>
                          {x.sms_code} · {x.sms_name}
                        </td>
                        <td>
                          <b>{x.store_code}</b>
                        </td>
                        <td>{x.store_name}</td>
                        <td>
                          <Badge>{x.active ? "ACTIVE" : "INACTIVE"}</Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </FilterableTable>
                </div>}
                </DataGrid>
              </section>
            </>
          )}
          {section === "materials" && (
            <section className="panel">
              <h2>Ferro Alloy Material Master</h2>
              <p className="muted">
                Maintain materials independently from their quality
                specifications.
              </p>
              <form
                className="inlineForm materialForm"
                onSubmit={async (e) => {
                  e.preventDefault();
                  if (await post("/config/materials", mat))
                    setMat({
                      material_code: "",
                      material_name: "",
                      material_description: "",
                      base_uom: "MT",
                      batch_managed: true,
                      active: true,
                    });
                }}
              >
                <label>
                  Material Code
                  <input
                    required
                    value={mat.material_code}
                    onChange={(e) =>
                      setMat({ ...mat, material_code: e.target.value })
                    }
                  />
                </label>
                <label>
                  Material Name
                  <input
                    required
                    value={mat.material_name}
                    onChange={(e) =>
                      setMat({ ...mat, material_name: e.target.value })
                    }
                  />
                </label>
                <label>
                  Material Description
                  <input
                    required
                    value={mat.material_description}
                    onChange={(e) =>
                      setMat({ ...mat, material_description: e.target.value })
                    }
                  />
                </label>
                <label>
                  Base UOM
                  <input
                    required
                    value={mat.base_uom}
                    onChange={(e) =>
                      setMat({ ...mat, base_uom: e.target.value })
                    }
                  />
                </label>
                <button className="primary">Add Material</button>
              </form>
              <DataGrid rows={mats} searchText={(m) => `${m.material_code} ${m.material_name} ${m.material_description} ${m.base_uom}`} sortOptions={[["Material code", (m) => m.material_code], ["Material name", (m) => m.material_name], ["Base UOM", (m) => m.base_uom], ["Status", (m) => m.active ? 0 : 1]]}>
              {(gridRows) =>
              <div className="tablewrap">
                <FilterableTable>
                  <thead>
                    <tr>
                      <th>Material Code</th>
                      <th>Material Name</th>
                      <th>Description</th>
                      <th>Base UOM</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {gridRows.map((m) => (
                      <tr key={m.id}>
                        <td>
                          <b>{m.material_code}</b>
                        </td>
                        <td>{m.material_name}</td>
                        <td>{m.material_description}</td>
                        <td>{m.base_uom}</td>
                        <td>
                          <Badge>{m.active ? "ACTIVE" : "INACTIVE"}</Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </FilterableTable>
              </div>
              }
              </DataGrid>
            </section>
          )}
          {section === "specs" && (
            <>
              <div className="newSpecAction">
                <button
                  type="button"
                  className="primary"
                  onClick={() => setNewSpecOpen(true)}
                >
                  + New Spec
                </button>
              </div>
              <section className="panel">
                <div className="panelTitle">
                  <div>
                    <h2>Quality Specification</h2>
                    <p className="muted">
                      Select a material to load its latest specification, then
                      change the attributes and create the next version.
                    </p>
                  </div>
                </div>
                <SpecificationExcel api={API} fetcher={apiFetch} materialId={spec.material_id} onSaved={()=>{void reload();setSpec({...spec,material_id:"",attributes:[]});setSpecGroupId("")}}/>
                <form onSubmit={saveSpec} className="formgrid">
                  <label>
                    Material
                    <select
                      required
                      value={spec.material_id}
                      onChange={(e) => loadSpecification(e.target.value)}
                    >
                      <option value="">Select material</option>
                      {mats.map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.material_code} · {m.material_name}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label>
                    New Version
                    <input readOnly value={spec.version || "V1"} />
                    <span className="hint">
                      Assigned automatically when this working copy is saved.
                    </span>
                  </label>
                  <div className="full specAttrs">
                    <div className="panelTitle">
                      <div>
                        <h2>Specification Attributes</h2>
                        <p className="muted">
                          Select a group to load all of its attributes, then
                          enter the specification values.
                        </p>
                      </div>
                      <label className="specGroupPicker">
                        Attribute Group
                        <select
                          value={specGroupId}
                          onChange={(e) => selectSpecGroup(e.target.value)}
                        >
                          <option value="">Select attribute group</option>
                          {groups
                            .filter((g) => g.active)
                            .map((g) => (
                              <option key={g.id} value={g.id}>
                                {g.group_code} · {g.group_name}
                              </option>
                            ))}
                        </select>
                      </label>
                    </div>
                    {specGroupNotice && (
                      <div className="groupNotice">{specGroupNotice}</div>
                    )}
                    {spec.attributes.map((a: any, i: number) => {
                      const definition = attrs.find(
                        (x) => x.id === a.attribute_id,
                      );
                      const groupName =
                        groups.find((g) => g.id === a.group_id)?.group_name ||
                        "";
                      if (!definition) return null;
                      return (
                        <div className="specRow" key={a.attribute_id}>
                          <span className="groupTag">{groupName}</span>
                          <span>
                            <b>{definition.attribute_code}</b> ·{" "}
                            {definition.attribute_name}
                            <small>
                              {definition.data_type === "NUMERIC"
                                ? ` (${definition.uom || "No UOM"})`
                                : ` (${definition.data_type})`}
                            </small>
                          </span>
                          {definition.data_type === "NUMERIC" ? (
                            <>
                              <input
                                type="number"
                                step="any"
                                placeholder="Minimum value"
                                value={a.lsl}
                                onChange={(e) => {
                                  const x = [...spec.attributes];
                                  x[i] = { ...a, lsl: e.target.value };
                                  setSpec({ ...spec, attributes: x });
                                }}
                              />
                              <input
                                required
                                type="number"
                                step="any"
                                min={a.lsl || undefined}
                                max={a.usl || undefined}
                                placeholder="Aim value *"
                                value={a.aim_value}
                                onChange={(e) => {
                                  const x = [...spec.attributes];
                                  x[i] = { ...a, aim_value: e.target.value };
                                  setSpec({ ...spec, attributes: x });
                                }}
                              />
                              <input
                                type="number"
                                step="any"
                                placeholder="Maximum value"
                                value={a.usl}
                                onChange={(e) => {
                                  const x = [...spec.attributes];
                                  x[i] = { ...a, usl: e.target.value };
                                  setSpec({ ...spec, attributes: x });
                                }}
                              />
                            </>
                          ) : definition.data_type === "CATEGORY" ? (
                            <>
                              <select
                                required
                                value={a.target_value}
                                onChange={(e) => {
                                  const x = [...spec.attributes];
                                  x[i] = { ...a, target_value: e.target.value };
                                  setSpec({ ...spec, attributes: x });
                                }}
                              >
                                <option value="">Select required value</option>
                                {definition.category_options.map(
                                  (option: string) => (
                                    <option key={option}>{option}</option>
                                  ),
                                )}
                              </select>
                              <span />
                              <span />
                            </>
                          ) : (
                            <>
                              <select
                                required
                                value={a.target_value}
                                onChange={(e) => {
                                  const x = [...spec.attributes];
                                  x[i] = { ...a, target_value: e.target.value };
                                  setSpec({ ...spec, attributes: x });
                                }}
                              >
                                <option value="">Select required value</option>
                                <option value="YES">Yes</option>
                                <option value="NO">No</option>
                              </select>
                              <span />
                              <span />
                            </>
                          )}
                          <label className="check">
                            <input
                              type="checkbox"
                              checked={a.mandatory}
                              onChange={(e) => {
                                const x = [...spec.attributes];
                                x[i] = { ...a, mandatory: e.target.checked };
                                setSpec({ ...spec, attributes: x });
                              }}
                            />{" "}
                            Mandatory
                          </label>
                          <button
                            type="button"
                            onClick={() =>
                              setSpec({
                                ...spec,
                                attributes: spec.attributes.filter(
                                  (_: any, j: number) => j !== i,
                                ),
                              })
                            }
                          >
                            Remove
                          </button>
                        </div>
                      );
                    })}
                    {!spec.attributes.length && (
                      <div className="empty smallEmpty">
                        Select an attribute group to load its attributes.
                      </div>
                    )}
                  </div>
                  <div className="full actions">
                    <button className="primary">
                      Save Dated Specification
                    </button>
                  </div>
                </form>
              </section>
              <section className="panel">
                <h2>Specification Version History</h2>
                <p className="muted">
                  The latest version is enabled for new transactions. Older
                  versions remain available only for historical transaction
                  traceability.
                </p>
                <DataGrid rows={specs} searchText={(s) => `${s.material_code} ${s.material_name} ${s.version} ${s.status} ${s.attributes.map((a: any) => a.code).join(" ")}`} sortOptions={[["Created at", (s) => s.created_at], ["Material", (s) => s.material_name], ["Version", (s) => s.version], ["Status", (s) => s.is_current ? 0 : 1]]}>
                {(gridRows) =>
                <div className="tablewrap">
                  <FilterableTable>
                    <thead>
                      <tr>
                        <th>Material</th>
                        <th>Version</th>
                        <th>Created At</th>
                        <th>Attributes</th>
                        <th>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {gridRows.map((s) => (
                        <tr key={s.id}>
                          <td>
                            <b>{s.material_code}</b>
                            <br />
                            <small>{s.material_name}</small>
                          </td>
                          <td>
                            <Badge>{s.version}</Badge>
                          </td>
                          <td>{new Date(s.created_at).toLocaleString()}</td>
                          <td>
                            {s.attributes.map((a: any) => a.code).join(", ")}
                          </td>
                          <td>
                            <Badge>
                              {s.is_current ? "ENABLED" : "DISABLED"}
                            </Badge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </FilterableTable>
                </div>
                }
                </DataGrid>
              </section>
              <section className="panel">
                <h2>Version Change Audit Log</h2>
                <p className="muted">
                  Permanent change history retained for the specification audit
                  report.
                </p>
                <DataGrid rows={specLogs} searchText={(x) => `${x.material_code} ${x.material_name} ${x.previous_version || ""} ${x.new_version} ${x.changed_by}`} sortOptions={[["Changed at", (x) => x.changed_at], ["Material", (x) => x.material_name], ["New version", (x) => x.new_version], ["Changed by", (x) => x.changed_by]]}>
                {(gridRows) =>
                <div className="tablewrap">
                  <FilterableTable>
                    <thead>
                      <tr>
                        <th>Changed At</th>
                        <th>Material</th>
                        <th>Version Change</th>
                        <th>Added</th>
                        <th>Modified</th>
                        <th>Deleted</th>
                        <th>Changed By</th>
                      </tr>
                    </thead>
                    <tbody>
                      {gridRows.map((x) => (
                        <tr key={x.id}>
                          <td>{new Date(x.changed_at).toLocaleString()}</td>
                          <td>
                            <b>{x.material_code}</b>
                            <br />
                            <small>{x.material_name}</small>
                          </td>
                          <td>
                            {x.previous_version || "—"} → <b>{x.new_version}</b>
                          </td>
                          <td>{x.change_summary.added}</td>
                          <td>{x.change_summary.modified}</td>
                          <td>{x.change_summary.removed}</td>
                          <td>{x.changed_by}</td>
                        </tr>
                      ))}
                    </tbody>
                  </FilterableTable>
                  {!gridRows.length && (
                    <div className="empty smallEmpty">
                      Version changes will appear here after the next
                      specification is created.
                    </div>
                  )}
                </div>
                }
                </DataGrid>
              </section>
            </>
          )}
          {section === "suppliers" && (
            <section className="panel">
              <h2>Supplier Master</h2>
              <p className="muted">
                Disable a supplier to prevent it from being selected for new
                incoming receipts. Historical receipts remain unchanged and
                traceable.
              </p>
              <form
                className="inlineForm"
                onSubmit={async (e) => {
                  e.preventDefault();
                  if (await post("/config/suppliers", sup))
                    setSup({
                      supplier_code: "",
                      supplier_name: "",
                      active: true,
                    });
                }}
              >
                <label>
                  Supplier Code
                  <input
                    required
                    value={sup.supplier_code}
                    onChange={(e) =>
                      setSup({ ...sup, supplier_code: e.target.value })
                    }
                  />
                </label>
                <label>
                  Supplier Name
                  <input
                    required
                    value={sup.supplier_name}
                    onChange={(e) =>
                      setSup({ ...sup, supplier_name: e.target.value })
                    }
                  />
                </label>
                <button className="primary">Add Supplier</button>
              </form>
              <DataGrid rows={sups} searchText={(s) => `${s.supplier_code} ${s.supplier_name} ${s.active ? "active" : "inactive"}`} sortOptions={[["Supplier code", (s) => s.supplier_code], ["Supplier name", (s) => s.supplier_name], ["Status", (s) => s.active ? 0 : 1]]}>
              {(gridRows) => <div className="tablewrap">
              <FilterableTable>
                <thead>
                  <tr>
                    <th>Code</th>
                    <th>Supplier</th>
                    <th>Status</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {gridRows.map((s) => (
                    <tr key={s.id}>
                      <td>
                        <b>{s.supplier_code}</b>
                      </td>
                      <td>{s.supplier_name}</td>
                      <td>
                        <Badge>{s.active ? "ACTIVE" : "INACTIVE"}</Badge>
                      </td>
                      <td>
                        <button
                          type="button"
                          className={s.active ? "dangerAction" : "primary"}
                          onClick={async () => {
                            const action = s.active ? "disable" : "enable";
                            if (
                              !confirm(
                                `Are you sure you want to ${action} ${s.supplier_name}?`,
                              )
                            )
                              return;
                            const r = await apiFetch(
                              API + `/config/suppliers/${s.id}/status`,
                              {
                                method: "PATCH",
                                headers: { "Content-Type": "application/json" },
                                body: JSON.stringify({ active: !s.active }),
                              },
                            );
                            if (r.ok) {
                              notify(
                                `Supplier ${s.supplier_name} ${s.active ? "disabled" : "enabled"}.`,
                              );
                              await reload();
                            } else {
                              const e = await r.json();
                              notify(
                                e.detail || "Unable to update supplier status",
                              );
                            }
                          }}
                        >
                          {s.active ? "Disable" : "Enable"}
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </FilterableTable>
              </div>}
              </DataGrid>
            </section>
          )}
          {section === "attributes" && (
            <>
              <section className="panel">
                <h2>Attribute Groups</h2>
                <p className="muted">
                  Create logical groups such as Chemistry, Physical Properties,
                  or Visual Inspection.
                </p>
                <form
                  className="inlineForm groupForm"
                  onSubmit={async (e) => {
                    e.preventDefault();
                    if (await post("/config/attribute-groups", group))
                      setGroup({
                        group_code: "",
                        group_name: "",
                        description: "",
                        active: true,
                      });
                  }}
                >
                  <label>
                    Group Code
                    <input
                      required
                      value={group.group_code}
                      onChange={(e) =>
                        setGroup({ ...group, group_code: e.target.value })
                      }
                    />
                  </label>
                  <label>
                    Group Name
                    <input
                      required
                      value={group.group_name}
                      onChange={(e) =>
                        setGroup({ ...group, group_name: e.target.value })
                      }
                    />
                  </label>
                  <label>
                    Description
                    <input
                      value={group.description}
                      onChange={(e) =>
                        setGroup({ ...group, description: e.target.value })
                      }
                    />
                  </label>
                  <button className="primary">Add Group</button>
                </form>
                <DataGrid rows={groups} searchText={(g) => `${g.group_code} ${g.group_name} ${g.description || ""}`} sortOptions={[["Group code", (g) => g.group_code], ["Group name", (g) => g.group_name], ["Status", (g) => g.active ? 0 : 1]]}>
                {(gridRows) => <div className="tablewrap">
                <FilterableTable>
                  <thead>
                    <tr>
                      <th>Code</th>
                      <th>Attribute Group</th>
                      <th>Description</th>
                      <th>Status</th>
                    </tr>
                  </thead>
                  <tbody>
                    {gridRows.map((g) => (
                      <tr key={g.id}>
                        <td>
                          <b>{g.group_code}</b>
                        </td>
                        <td>{g.group_name}</td>
                        <td>{g.description || "—"}</td>
                        <td>
                          <Badge>{g.active ? "ACTIVE" : "INACTIVE"}</Badge>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </FilterableTable>
                </div>}
                </DataGrid>
              </section>
              <section className="panel">
                <h2>Quality Attributes</h2>
                <p className="muted">
                  Select an attribute group to view its attributes or add a new
                  one.
                </p>
                <form
                  className="attributeForm"
                  onSubmit={async (e) => {
                    e.preventDefault();
                    const body = {
                      ...attr,
                      category_options:
                        attr.data_type === "CATEGORY"
                          ? attr.category_options
                              .split(",")
                              .map((x: string) => x.trim())
                              .filter(Boolean)
                          : [],
                    };
                    if (await post("/config/quality-attributes", body))
                      setAttr(emptyAttr);
                  }}
                >
                  <label>
                    Attribute Group
                    <select
                      required
                      value={attr.group_id}
                      onChange={(e) =>
                        setAttr({ ...attr, group_id: e.target.value })
                      }
                    >
                      <option value="">Select group</option>
                      {groups
                        .filter((g) => g.active)
                        .map((g) => (
                          <option key={g.id} value={g.id}>
                            {g.group_code} · {g.group_name}
                          </option>
                        ))}
                    </select>
                  </label>
                  <label>
                    Attribute Code
                    <input
                      required
                      value={attr.attribute_code}
                      onChange={(e) =>
                        setAttr({ ...attr, attribute_code: e.target.value })
                      }
                    />
                  </label>
                  <label>
                    Attribute Name
                    <input
                      required
                      value={attr.attribute_name}
                      onChange={(e) =>
                        setAttr({ ...attr, attribute_name: e.target.value })
                      }
                    />
                  </label>
                  <label>
                    Attribute Type
                    <select
                      value={attr.data_type}
                      onChange={(e) =>
                        setAttr({ ...attr, data_type: e.target.value })
                      }
                    >
                      <option value="NUMERIC">Numeric</option>
                      <option value="CATEGORY">Category</option>
                      <option value="BOOLEAN">Yes / No</option>
                    </select>
                  </label>
                  {attr.data_type === "NUMERIC" && (
                    <>
                      <label>
                        UOM
                        <input
                          value={attr.uom}
                          onChange={(e) =>
                            setAttr({ ...attr, uom: e.target.value })
                          }
                        />
                      </label>
                      <label>
                        Decimal Places
                        <input
                          type="number"
                          min="0"
                          max="6"
                          value={attr.precision_scale}
                          onChange={(e) =>
                            setAttr({
                              ...attr,
                              precision_scale: Number(e.target.value),
                            })
                          }
                        />
                      </label>
                    </>
                  )}
                  {attr.data_type === "CATEGORY" && (
                    <label className="wideField">
                      Allowed Values
                      <input
                        required
                        placeholder="Example: Red, Amber, Green"
                        value={attr.category_options}
                        onChange={(e) =>
                          setAttr({ ...attr, category_options: e.target.value })
                        }
                      />
                      <span className="hint">Separate values with commas.</span>
                    </label>
                  )}
                  <label>
                    Test Method
                    <input
                      value={attr.test_method}
                      onChange={(e) =>
                        setAttr({ ...attr, test_method: e.target.value })
                      }
                    />
                  </label>
                  <button className="primary">Add Attribute</button>
                </form>
                <DataGrid rows={visibleAttrs} searchText={(a) => `${a.group_name} ${a.attribute_code} ${a.attribute_name} ${a.data_type} ${a.uom || ""}`} sortOptions={[["Attribute code", (a) => a.attribute_code], ["Attribute name", (a) => a.attribute_name], ["Type", (a) => a.data_type], ["Status", (a) => a.active ? 0 : 1]]}>
                {(gridRows) =>
                <div className="tablewrap">
                  <FilterableTable>
                    <thead>
                      <tr>
                        <th>Group</th>
                        <th>Code</th>
                        <th>Quality Attribute</th>
                        <th>Type</th>
                        <th>Configuration</th>
                        <th>Status</th>
                      </tr>
                    </thead>
                    <tbody>
                      {gridRows.map((a) => (
                        <tr key={a.id}>
                          <td>{a.group_name}</td>
                          <td>
                            <b>{a.attribute_code}</b>
                          </td>
                          <td>{a.attribute_name}</td>
                          <td>{a.data_type}</td>
                          <td>
                            {a.data_type === "NUMERIC"
                              ? a.uom || "No UOM"
                              : a.data_type === "CATEGORY"
                                ? a.category_options.join(", ")
                                : "Yes / No"}
                          </td>
                          <td>
                            <Badge>{a.active ? "ACTIVE" : "INACTIVE"}</Badge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </FilterableTable>
                  {!attr.group_id && (
                    <div className="empty smallEmpty">
                      Select an attribute group to view its attributes.
                    </div>
                  )}
                  {attr.group_id && !gridRows.length && (
                    <div className="empty smallEmpty">
                      No attributes are available in this group.
                    </div>
                  )}
                </div>
                }
                </DataGrid>
              </section>
            </>
          )}
        </div>
      </div>}
    </>
  );
}
const batchIconPaths = {
  package: <><path d="m12 3 9 5v8l-9 5-9-5V8l9-5Z M3 8l9 5 9-5 M12 13v8 M7.5 5.5l9 5"/></>,
  clipboard: <><rect x="5" y="5" width="14" height="16" rx="2"/><rect x="9" y="3" width="6" height="4" rx="1"/><path d="M9 12h6 M9 16h6"/></>,
  truck: <><path d="M3 5h12v12H3z M15 9h4l3 4v4h-7 M15 13h7"/><circle cx="7" cy="18" r="2"/><circle cx="18" cy="18" r="2"/></>,
  weight: <><path d="M6 8h12l3 13H3L6 8Z"/><circle cx="12" cy="5" r="3"/></>,
  file: <><path d="M5 3h9l5 5v13H5z M14 3v6h5 M8 13h8 M8 17h8"/></>,
  calendar: <><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M7 3v4 M17 3v4 M3 10h18 M7 14h2 M12 14h2 M7 17h2 M12 17h2"/></>,
  layers: <><path d="m12 3 10 5-10 5L2 8l10-5Z M2 12l10 5 10-5 M2 16l10 5 10-5"/></>,
  shield: <><path d="m12 3 8 3v6c0 4-3 7-8 9-5-2-8-5-8-9V6l8-3Z M8 12l3 3 5-6"/></>,
  factory: <><path d="M3 21V10l6 4V9l6 4V3h4l2 18H3Z M7 17h1 M11 17h1 M15 17h1"/></>,
  check: <><circle cx="12" cy="12" r="9"/><path d="m8 12 3 3 5-6"/></>,
  alert: <><path d="m12 3 10 18H2L12 3Z M12 9v5 M12 17h.01"/></>,
  clock: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,
  x: <><circle cx="12" cy="12" r="9"/><path d="m9 9 6 6 M15 9l-6 6"/></>,
  tag: <><path d="M3 3h9l9 9-9 9-9-9V3Z"/><circle cx="7.5" cy="7.5" r="1"/></>,
  pin: <><path d="M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="2.5"/></>,
  chart: <><path d="M3 3v18h18 M6 15l4-5 4 3 6-7"/></>,
  filter: <><path d="M3 4h18l-7 8v6l-4 2v-8L3 4Z"/></>,
  flask: <><path d="M9 3h6 M10 3v7L4 19a1 1 0 0 0 1 2h14a1 1 0 0 0 1-2l-6-9V3 M7 15h10"/></>,
  list: <><path d="M8 5h13 M8 12h13 M8 19h13 M3 5h.01 M3 12h.01 M3 19h.01"/></>,
  lock: <><rect x="4" y="10" width="16" height="11" rx="2"/><path d="M8 10V7a4 4 0 1 1 8 0v3 M12 14v3"/></>,
};
type BatchIconName = keyof typeof batchIconPaths;
function BatchIcon({ name }: { name: BatchIconName }) {
  return <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">{batchIconPaths[name]}</svg>;
}
function BatchInfoTile({ label, value, icon, tone }: { label: string; value: React.ReactNode; icon: BatchIconName; tone?: string }) {
  return <div className="batchInfoTile"><div className="batchInfoText"><span className="batchInfoLabel design4CardHeading"><BatchIcon name={icon}/><span>{label}</span></span><strong className={tone ? `batchInfoStatus ${tone}` : undefined}>{value === null || value === undefined || value === "" ? "—" : value}</strong></div></div>;
}
function ReportHeading({ icon, children, level = 2 }: { icon: BatchIconName; children: React.ReactNode; level?: 2 | 3 }) {
  const Tag = level === 3 ? "h3" : "h2";
  return <Tag className="design4Heading"><BatchIcon name={icon}/><span>{children}</span></Tag>;
}
function ReportTiles({ children }: { children: React.ReactNode }) {
  return <div className="design4Tiles">{children}</div>;
}
const overviewIcons: Record<string, BatchIconName> = { "Total Receipts":"package", "Pending Sampling":"clock", "Lab Pending":"flask", "Quality Review":"shield", "On Hold":"lock", "Released":"check", "Rejected":"x" };
const performanceIcons: Record<string, BatchIconName> = { ACCEPTED:"check", ACCEPTED_WITH_DEVIATION:"alert", REJECTED:"x", OTHER:"clock" };
const attentionReportIcons: Record<string, BatchIconName> = { R01:"alert", R02:"factory", R03:"layers", R04:"chart", R05:"clipboard" };
function SpcMetricTiles({ stats }: { stats: any }) {
  return <ReportTiles>
    <BatchInfoTile label="Mean" value={stats.mean?.toFixed(3) ?? "—"} icon="chart"/>
    <BatchInfoTile label="Sigma" value={stats.sigma?.toFixed(3) ?? "—"} icon="chart"/>
    <BatchInfoTile label="LCL / UCL" value={`${stats.lcl?.toFixed(3) ?? "—"} / ${stats.ucl?.toFixed(3) ?? "—"}`} icon="shield"/>
    <BatchInfoTile label="Cpk" value={stats.cpk?.toFixed(2) ?? "—"} icon="check"/>
  </ReportTiles>;
}

function SampleIdentifierQr({value}:{value:string}) {
  const qr=qrcode(0,'M');qr.addData(value);qr.make();const size=qr.getModuleCount();
  const cells:string[]=[];for(let row=0;row<size;row++)for(let col=0;col<size;col++)if(qr.isDark(row,col))cells.push(`M${col+4} ${row+4}h1v1h-1z`);
  return <svg viewBox={`0 0 ${size+8} ${size+8}`} role="img" aria-label={`QR code for ${value}`} shapeRendering="crispEdges"><title>{value}</title><rect width={size+8} height={size+8} fill="white"/><path d={cells.join('')} fill="#14263e"/></svg>;
}
function BatchInformation({ r }: { r: any }) {
  const sample=r.samples?.[0];
  const humanize=(value:string)=>value?value.toLowerCase().replace(/_/g,' ').replace(/\b\w/g,c=>c.toUpperCase()):'—';
  const date=(value:string,dateOnly=false)=>value?(dateOnly?new Date(value).toLocaleDateString():new Date(value).toLocaleString()):'—';
  const location=[r.location?.plant_name||r.location?.plant_code,r.location?.sms_name||r.location?.sms_code,r.location?.store_name||r.location?.store_code].filter(Boolean).join(' / ');
  const field=(label:string,value:React.ReactNode)=><div className="limsField" key={label}><dt>{label}</dt><dd>{value??'—'}</dd></div>;
  const identifier=sample?.sample_no||r.receipt_no;
  const finalDesignation=r.final_designation;
  const finalHours=finalDesignation?.tat_hours;
  const duration=typeof finalHours==='number'?`${Math.floor(Math.round(finalHours*60)/60)} hours and ${Math.round(finalHours*60)%60} minutes`:null;
  return <section className="panel batchInfoPanel limsIdentityPanel" aria-label="Batch and sample identification">
    <div className="limsCardHeader"><span><BatchIcon name="flask"/> SAMPLE IDENTIFICATION</span><span className={`limsFinalTag ${sample?.is_final||finalDesignation?'isFinal':''}`}>{sample?.is_final||finalDesignation?'Final sample marked':r.resample_sequence>0?`Resample · ${r.resample_sequence}`:'Initial sample'}</span></div>
    {finalDesignation&&<p className="limsFinalNarrative"><b>{finalDesignation.sample_no}</b> was marked as the final sample by <b>{finalDesignation.marked_by||'an unrecorded user'}</b>{finalDesignation.marked_at?` on ${new Date(finalDesignation.marked_at+'Z').toLocaleString()}`:''}. {duration?`Total quality turnaround was ${duration}, from original receipt ${finalDesignation.initial_receipt} to the latest completed quality disposition, including ${finalDesignation.resamples} resampling sequence${finalDesignation.resamples===1?'':'s'}.`:'Total quality turnaround is unavailable because the completed sampling chain or its timestamp order could not be verified.'}</p>}
    <div className="limsIdentityHero"><div className="limsIdentityMain"><span className="limsOverline">{sample?'Laboratory sample ID':'Receipt ID · awaiting sample'}</span><h2>{identifier}</h2><p>{r.material?.name||r.material?.description}<span>{r.material?.code}</span></p><div className="limsStateRow"><span><i className={r.release_state==='RELEASED'?'released':''}/>{humanize(r.release_state)}</span><span>{humanize(sample?.sample_status||r.status)}</span>{sample?.sample_status==='RESULTS_APPROVED'&&!sample.is_final&&r.can_mark_final===true&&<span className="limsFinalPending" title="Approved sample awaiting final designation">Final sampling pending</span>}</div></div><figure className="limsQr"><SampleIdentifierQr value={identifier}/><figcaption>Scan {sample?'sample':'receipt'} ID</figcaption></figure></div>
    {r.quality_disposition&&<div className="limsDispositionDecision"><b>{humanize(r.quality_disposition.disposition)}</b>{r.quality_disposition.applicable_grade&&<p><strong>Applicable only for grade:</strong> {r.quality_disposition.applicable_grade}</p>}{r.quality_disposition.reason_text&&<p><strong>Disposition remarks:</strong> {r.quality_disposition.reason_text}</p>}</div>}
    <dl className="limsEssentialFields">{field('Supplier',r.supplier?.name)}{field('Supplier batch',r.supplier_batch_no)}{field('Internal batch',r.internal_batch_no)}{field('Quantity',`${r.quantity??'—'} ${r.uom||''}`)}{field('Receipt',r.receipt_no)}{field('Received',date(r.receipt_datetime))}{field('Specification',r.specification?.version)}{field('Sequence',`${r.resample_sequence??0} · ${r.resample_sequence>0?'Resampling':'Initial'}`)}</dl>
    <div className="limsTraceability"><BatchIcon name="tag"/><div><span>Material identity</span><code>{r.material_identity||'—'}</code></div></div>
    <details className="limsAdditional"><summary>Logistics &amp; traceability <span>View details</span></summary><dl className="limsEssentialFields">{field('GRN',r.grn_no)}{field('Purchase order',r.po_no)}{field('Vehicle',r.vehicle_no)}{field('Supplier code',r.supplier?.code)}{field('Specification validity',`${date(r.specification?.effective_from,true)} – ${date(r.specification?.effective_to,true)}`)}{r.resample_sequence>0&&field('Source receipt',r.resample_source_receipt||'Historical match')}{field('Location',location)}{sample?.is_final&&field('Final designation',`${sample.finalized_by||'—'} · ${date(sample.finalized_at+'Z')}`)}</dl></details>
  </section>;
}

function BatchRecordPreviewContent({r}:{r:any}) {
 const quality=r.quality_summary||{};
 return <><section className="batchPreviewHero"><div><span className="eyebrow">{r.receipt_no}</span><h2>{r.material?.code} · {r.material?.name}</h2><p>{r.supplier?.name} · Supplier batch {r.supplier_batch_no}</p></div><div><Badge>{r.status}</Badge> <Badge>{r.release_state}</Badge></div></section><div className="batchPreviewColumns"><BatchInformation r={r}/><section className="panel"><h2>Locked Applicable Quality Specification <small>{r.specification?.version}</small></h2><div className="tablewrap"><FilterableTable><thead><tr><th>Attribute</th><th>Unit</th><th>Minimum</th><th>Aim / target</th><th>Maximum</th></tr></thead><tbody>{r.specification?.attributes?.map((a:any)=><tr key={a.id}><td>{a.code} · {a.name}</td><td>{a.uom||'—'}</td><td>{a.lsl??'—'}</td><td>{a.aim_value??a.target_value??'—'}</td><td>{a.usl??'—'}</td></tr>)}</tbody></FilterableTable></div><h3>Approved result summary</h3><div className="batchPreviewMetrics">{[['total','Results'],['pass','Pass'],['fail','Fail'],['pending','Pending evaluation']].map(([key,label])=><div key={key}><span>{label}</span><b>{quality[key]??0}</b></div>)}</div></section></div><section className="panel"><h3>Samples on this receipt</h3><div className="tablewrap"><FilterableTable><thead><tr><th>Sample identification</th><th>Type</th><th>Status</th><th>Final designation</th></tr></thead><tbody>{r.samples?.map((sample:any)=><tr key={sample.id}><td>{sample.sample_no}</td><td>{sample.sample_type}</td><td>{sample.sample_status}</td><td>{sample.is_final?`Final · ${sample.finalized_by||'User not recorded'}`:'Not final'}</td></tr>)}</tbody></FilterableTable>{!r.samples?.length&&<p className="muted">No sample created for this receipt.</p>}</div></section><section className="panel"><WorkflowStageAudit rows={r.workflow_log} groups={r.sample_audit_log} currentReceipt={r.id}/></section></>;
}

type WorkflowChange = { field: string; before: string | null; after: string | null };
type WorkflowLogRow = { id: string; stage_order: number; stage: string; sample_no?: string; completed: boolean; source: "recorded" | "historical" | "pending"; changes: WorkflowChange[]; username?: string; user?: string; changed_at?: string; date_label?: string };
function WorkflowStageAudit({rows,groups,currentReceipt}:{rows?:WorkflowLogRow[];groups?:any[];currentReceipt:string}) {
 const [selected,setSelected]=useState<number|null>(null);
 const stages=Array.from(new Map((rows||[]).map(row=>[row.stage_order,row.stage])).entries()).sort((a,b)=>a[0]-b[0]);
 const completed=new Set((rows||[]).filter(row=>row.completed).map(row=>row.stage_order));
 const current=Math.max(0,...completed),next=stages.find(([order])=>!completed.has(order))?.[0];
 const phases=[{name:'Intake',sub:'Register & prepare',icon:'package' as BatchIconName,min:1,max:2},{name:'Sampling & laboratory',sub:'Collect, transfer & test',icon:'flask' as BatchIconName,min:3,max:7},{name:'Review & disposition',sub:'Validate & decide',icon:'shield' as BatchIconName,min:8,max:11}];
 const scoped=groups?.map(group=>({...group,total_events:group.events.length,receipt_created_at:group.events.find((event:any)=>event.stage_order===1)?.changed_at,selected_stage:selected,events:group.events.filter((event:any)=>event.stage_order===selected),historical:group.historical.filter((row:any)=>row.stage_order===selected)}));
 return <section className="workflowLog bpmWorkflow" aria-label="Workflow stages and audit trail"><div className="bpmHeader"><div><span className="bpmEyebrow">PROCESS JOURNEY</span><h3>Sample lifecycle</h3><p>Select a work stage to view its audit trail across the initial sample and resamples.</p></div><div className="bpmProgress"><span><strong>{completed.size}</strong> / {stages.length} stages completed</span><progress value={completed.size} max={stages.length||1}/></div></div><div className="bpmLegend"><span><i className="done"/>Completed</span><span><i className="current"/>Latest completed</span><span><i/>Pending</span><small>Current receipt · process order →</small></div>
 <div className="bpmPhases" aria-label="Defined workflow stages">{phases.map((phase,i)=><section className="bpmPhase" key={phase.name} aria-label={phase.name}><div className="bpmPhaseHeader"><span className="bpmPhaseIcon"><BatchIcon name={phase.icon}/></span><div><h4>{phase.name}</h4><p>{phase.sub}</p></div>{i<2&&<span className="bpmPhaseArrow" aria-hidden="true">→</span>}</div><ol>{stages.filter(([order])=>order>=phase.min&&order<=phase.max).map(([order,name])=><li key={order} className={`${completed.has(order)?'done':''} ${current===order?'current':''}`}><button type="button" aria-label={`Stage ${order}: ${name}`} aria-expanded={selected===order} aria-controls="work-stage-audit" className={selected===order?'selected':''} onClick={()=>setSelected(selected===order?null:order)}><span className="bpmNode">{completed.has(order)?<BatchIcon name="check"/>:String(order).padStart(2,'0')}</span><span className="bpmNodeLabel">{name}<small>{current===order?'Latest completed':completed.has(order)?'Completed':next===order?'Next stage':'Pending'}</small></span><span className="bpmNodeMore" aria-hidden="true">{selected===order?'−':'+'}</span></button></li>)}</ol></section>)}</div>
 {selected!==null?<section id="work-stage-audit" className="workStageAudit" aria-label="Selected work stage audit"><button type="button" className="workStageAuditClose" aria-label="Close stage audit" onClick={()=>setSelected(null)}>Close ×</button><SampleAuditLog key={selected} groups={scoped} currentReceipt={currentReceipt} stageName={stages.find(([order])=>order===selected)?.[1]}/></section>:<p className="bpmFootnote">Click a stage to inspect its chronological audit log. Each change retains its original username and timestamp.</p>}</section>;
}
function SampleAuditLog({groups,currentReceipt,stageName}:{groups?:any[];currentReceipt:string;stageName?:string}) {
 const formatTime=(value:string)=>value?new Date(value).toLocaleString('en-GB',{day:'2-digit',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit',hourCycle:'h23',timeZone:'Asia/Kolkata'}):'Timestamp not recorded';
 return <section className="sampleAudit" aria-label="Chronological sample audit log"><div className="sampleAuditHeading"><div><span className="bpmEyebrow">TRACEABILITY / AUDIT TRAIL</span><h3>{stageName?`${stageName} · Audit log`:"Sample audit log"}</h3><p>Initial sample and resamples in sampling sequence. Actions within each sequence run oldest to newest.</p></div><span>{groups?.length||0} sampling sequences</span></div>
 {!groups?<p className="muted">Audit log unavailable. Refresh the record.</p>:groups.map(group=><details className="sampleAuditGroup" key={group.receipt_id} open={true}><summary><span className="sampleAuditSeq">{String(group.sequence).padStart(2,'0')}</span><span><strong>{group.sequence===0?'Initial sampling':`Resample ${group.sequence}`}</strong><small>{group.receipt_no}{group.receipt_id===currentReceipt?' · Current receipt':''}</small></span><span className="sampleAuditCount">{group.events.length?`${group.events.length} recorded actions`:group.historical.length?'Historical summary available':'Stage not reached'}</span></summary><div className="sampleAuditSamples">{group.samples.length?group.samples.map((sample:any)=><span key={sample.id}><BatchIcon name="flask"/><b>{sample.sample_no}</b><small>{sample.status.replace(/_/g,' ')}{sample.is_final?' · FINAL':''}</small></span>):<span>Receipt status: <b>{group.status.replace(/_/g,' ')}</b> · No sample created yet</span>}</div>
 <ol className="sampleAuditTimeline">{group.events.map((event:any,index:number)=><li key={event.id}><span className="sampleAuditMarker">{index+1}</span><div className="sampleAuditEvent"><div className="sampleAuditEventTop"><h4>{event.action}</h4><time dateTime={event.changed_at}>{formatTime(event.changed_at)} <span>IST</span></time></div><div className="sampleAuditActor"><span>Username <b>{event.username||'Not recorded'}</b></span>{event.user&&<span>{event.user}</span>}<span>{event.sample_no||'Receipt-level action'}</span></div><details className="sampleAuditChanges" open={group.events.length<4}><summary>{event.changes.length} field changes</summary><div className="sampleAuditChangeRows">{event.changes.map((change:any,i:number)=><div key={i}><span>{change.field}</span><div>{change.before!==null&&<><del>{change.before}</del><i aria-label="changed to">→</i></>}{change.after??'—'}</div><small>{event.username||'User not recorded'}</small><time dateTime={event.changed_at}>{formatTime(event.changed_at)} IST</time></div>)}</div></details></div></li>)}</ol>
 {!group.events.length&&<div className="sampleAuditEmpty"><strong>{group.historical.length?'Original audit event unavailable':group.samples.length?'No recorded action for the selected stage':'Sample workflow has not started'}</strong><p>{group.historical.length?'A historical stage summary is available below. Original usernames and action timestamps were not captured.':!group.samples.length?`This receipt is ${group.status.replace(/_/g,' ')} and has no sample. There is no ${stageName?`“${stageName}”`:'sample-stage'} event yet.`:'The selected stage has not been recorded for this sampling sequence.'}</p>{group.total_events>0&&!group.events.length&&<p>{group.total_events} recorded action{group.total_events===1?' is':'s are'} available in other stages.{group.receipt_created_at&&<> Receipt created on <b>{formatTime(group.receipt_created_at)} IST</b>. Select <b>Receipt created</b> in the process diagram to view that event.</>}</p>}</div>}{group.historical.length>0&&<details className="sampleAuditLegacy"><summary>{group.historical.length} historical stage summaries · original audit events unavailable</summary><p>These are inferred from stored records. They are not timestamped action logs; original actors and action times were not captured.</p>{group.historical.map((row:any)=><div key={row.id}>{row.stage}{row.sample_no?` · ${row.sample_no}`:''}</div>)}</details>}</details>)}<p className="sampleAuditFoot">Times shown in IST (UTC+05:30). Recorded events retain their original user, timestamp and field changes. Expanding a field-change section shows the same event attribution on every change.</p></section>;
}

function Detail({ r, act, tests, setTests, openTests, saveTests, resample }: any) {
  const [deviationClassificationOpen,setDeviationClassificationOpen]=useState(false);
  const [elementAttribute,setElementAttribute]=useState<any>(null);
  const [workbenchOpen,setWorkbenchOpen]=useState(false);
  const [comparisonOpen, setComparisonOpen] = useState(false),
    [comparisonTests, setComparisonTests] = useState<any[]>([]),
    [dispositionRemark, setDispositionRemark] = useState("");
  const sample = r.samples?.[0];
  const resultsLocked = sample?.sample_status !== "TESTING";
  const qualitySummary = r.quality_summary || { total: 0, pass: 0, fail: 0, pending: 0 };
  const allWithinSpecification = qualitySummary.total > 0 && qualitySummary.fail === 0 && qualitySummary.pending === 0;
  const hasDeviation = qualitySummary.fail > 0;
  return (
    <>
      {deviationClassificationOpen&&<DeviationAcceptance receipt={r.receipt_no} reason={dispositionRemark.trim()} onConfirm={grade=>act(`/receipts/${r.id}/disposition`,"POST",{disposition:"ACCEPTED_WITH_DEVIATION",reason_text:dispositionRemark.trim(),applicable_grade:grade})} close={()=>setDeviationClassificationOpen(false)}/>}
      {elementAttribute&&<ElementInsight receipt={r} attribute={elementAttribute} api={API} fetcher={apiFetch} renderRecord={record=><BatchInformation r={record}/>} close={()=>setElementAttribute(null)}/>}
      <section className="hero">
        <div>
          <span className="eyebrow">{r.receipt_no}</span>
          <h2>
            {r.material.code} · {r.material.description}
          </h2>
          <p>
            {r.supplier.name} · Supplier Batch {r.supplier_batch_no}
          </p>
        </div>
        <div>
          <Badge>{r.status}</Badge> <Badge>{r.release_state}</Badge> {r.can_resample===true&&resample&&<button onClick={()=>resample(r.id)}>Resampling</button>}
        </div>
      </section>
      <section className="detailgrid limsRecordGrid">
        <BatchInformation r={r}/>
      <section className="panel limsSpecificationPanel">
        <h2>
          Locked Applicable Quality Specification{" "}
          <small>{r.specification.version}</small>
        </h2>
        <DataGrid rows={r.specification.attributes} searchText={(a) => `${a.code} ${a.name} ${a.data_type || ""} ${a.uom || ""}`} sortOptions={[["Attribute", (a) => a.name], ["Code", (a) => a.code], ["Type", (a) => a.data_type || ""]]}>
        {(gridRows) => <div className="tablewrap">
        <FilterableTable>
          <thead>
            <tr>
              <th>Attribute</th>
              <th>Unit</th>
              <th>Minimum</th>
              <th>Aim</th>
              <th>Maximum</th>
            </tr>
          </thead>
          <tbody>
            {gridRows.map((a: any) => (
              <tr key={a.id}>
                <td>
                  <button type="button" className="elementAttributeLink" aria-label={`Explore ${a.code} · ${a.name}`} onClick={()=>setElementAttribute(a)}><span className="elementAttributeInitial">{a.code}</span><span>{a.name}</span></button>
                </td>
                <td>{a.uom}</td>
                <td>{a.lsl ?? "—"}</td>
                <td>{a.aim_value ?? a.target_value ?? "—"}</td>
                <td>{a.usl ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </FilterableTable>
        </div>}
        </DataGrid>
      </section>

        <div className="panel limsWorkflowPanel">
          <h2>Workflow</h2>
          <div className="workflow">
            {r.status === "DRAFT" && (
              <button
                className="primary"
                onClick={() => act(`/receipts/${r.id}/submit`)}
              >
                Submit for Sampling
              </button>
            )}
            {r.status === "PENDING_SAMPLING" && (
              <button
                className="primary"
                onClick={() =>
                  act(`/receipts/${r.id}/samples`, "POST", {
                    sample_type: r.resample_sequence>0?"RETEST":"INITIAL",
                    sampling_location: "Ferro Alloy Store",
                    sampling_method: "Composite",
                  })
                }
              >
                Create Sample
              </button>
            )}
            {sample?.sample_status === "CREATED" && (
              <button
                className="primary"
                onClick={() => act(`/samples/${sample.id}/collect`)}
              >
                Mark Sample Collected
              </button>
            )}
            {sample?.sample_status === "COLLECTED" && (
              <button
                className="primary"
                onClick={() => act(`/samples/${sample.id}/send-to-lab`)}
              >
                Send to Laboratory
              </button>
            )}
            {sample?.sample_status === "SENT_TO_LAB" && (
              <button
                className="primary"
                onClick={() => act(`/samples/${sample.id}/receive-at-lab`)}
              >
                Receive at Laboratory
              </button>
            )}
            {sample?.sample_status === "RECEIVED_AT_LAB" && (
              <button
                className="primary"
                onClick={() => act(`/samples/${sample.id}/start-testing`)}
              >
                Start Testing
              </button>
            )}
            {sample &&
              ["TESTING", "RESULTS_SUBMITTED", "RESULTS_APPROVED"].includes(
                sample.sample_status,
              ) && (
                <>
                  <button onClick={async () => {if(!tests.length)await openTests(sample);setWorkbenchOpen(true)}}>
                    Open Laboratory Workbench
                  </button>
                  <button className="comparisonAction" onClick={async () => { const response = await apiFetch(API + `/samples/${sample.id}/required-tests`); if (response.ok) setComparisonTests(await response.json()); setComparisonOpen(true); }}>
                    Specification vs Actual
                  </button>
                </>
              )}
            {sample?.sample_status === "RESULTS_SUBMITTED" && (
              <button
                className="primary"
                onClick={() => act(`/samples/${sample.id}/results/approve`)}
              >
                Approve Lab Results
              </button>
            )}
            {r.status === "UNDER_REVIEW" && (
              <>
                <label className="dispositionRemark">
                  Disposition Remarks
                  <textarea value={dispositionRemark} onChange={(event) => setDispositionRemark(event.target.value)} placeholder="Enter the quality review remarks…" rows={3} />
                </label>
                <button
                  className="primary"
                  disabled={!allWithinSpecification}
                  title={!allWithinSpecification ? "Accept is available only when all quality results are within specification" : "Accept batch"}
                  onClick={() =>
                    act(`/receipts/${r.id}/disposition`, "POST", {
                      disposition: "ACCEPTED",
                      reason_text: dispositionRemark.trim() || null,
                    })
                  }
                >
                  Accept Batch
                </button>
                <button
                  className="deviationAction"
                  disabled={!hasDeviation || !dispositionRemark.trim()}
                  title={!hasDeviation ? "Available only when one or more results are outside specification" : !dispositionRemark.trim() ? "Enter disposition remarks" : "Accept with deviation"}
                  onClick={() => setDeviationClassificationOpen(true)}
                >
                  Accept with Deviation
                </button>
                <button
                  className="rejectAction"
                  disabled={!hasDeviation || !dispositionRemark.trim()}
                  title={!hasDeviation ? "Reject is available only when one or more results are outside specification" : !dispositionRemark.trim() ? "Enter disposition remarks" : "Reject batch"}
                  onClick={() =>
                      act(`/receipts/${r.id}/disposition`, "POST", {
                        disposition: "REJECTED",
                        reason_text: dispositionRemark.trim(),
                      })}
                >
                  Reject
                </button>
              </>
            )}
          </div>
          {r.status === "UNDER_REVIEW" && <div className={hasDeviation ? "dispositionRule deviation" : "dispositionRule pass"}>{hasDeviation ? `${qualitySummary.fail} result${qualitySummary.fail === 1 ? " is" : "s are"} outside specification. Accept with Deviation or Reject is available after entering remarks.` : allWithinSpecification ? "All quality results are within specification. Accept Batch is available." : "Disposition is unavailable until all mandatory approved results are complete."}</div>}
          {sample && (
            <p className="muted">
              Sample: <b>{sample.sample_no}</b> · {sample.sample_status}<br/>{sample.is_final?<span><b>Final sample</b> · {sample.finalized_by} · {new Date(sample.finalized_at+'Z').toLocaleString()}<br/>Resampling is locked for this material identity.</span>:<span><button type="button" disabled={sample.sample_status!=='RESULTS_APPROVED'||r.can_mark_final!==true} onClick={()=>act(`/samples/${sample.id}/mark-final`)}>Mark sample as final</button><br/><small>Requires approved results and the latest sampling sequence. Final designation permanently prevents additional sampling for this material identity; it does not release the batch.</small></span>}
            </p>
          )}
          <WorkflowStageAudit rows={r.workflow_log} groups={r.sample_audit_log} currentReceipt={r.id}/>
        </div>
      </section>
      {comparisonOpen && sample && (
        <div className="modalBackdrop" onClick={() => setComparisonOpen(false)}>
          <div className="specModal comparisonModal" onClick={(event) => event.stopPropagation()}>
            <div className="panelTitle">
              <div><PopupBrand/><span className="eyebrow">QUALITY RESULT COMPARISON</span><ReportHeading icon="shield">Specification vs Actual</ReportHeading><p className="muted">{r.receipt_no} · {sample.sample_no} · Specification {r.specification.version}</p></div>
              <button type="button" onClick={() => setComparisonOpen(false)}>×</button>
            </div>
            <ReportTiles><BatchInfoTile label="Receipt" value={r.receipt_no} icon="clipboard"/><BatchInfoTile label="Sampling Sequence" value={r.resample_sequence??0} icon="tag"/><BatchInfoTile label="Sample" value={sample.sample_no} icon="flask"/><BatchInfoTile label="Specification" value={r.specification.version} icon="layers"/></ReportTiles>
            <div className="comparisonLegend"><span><i className="comparisonDot pass"/>Within specification</span><span><i className="comparisonDot fail"/>Deviation</span><span><i className="comparisonDot pending"/>Result pending</span></div>
            <DataGrid rows={comparisonTests} searchText={(test) => `${test.code} ${test.name} ${test.uom || ""} ${test.lsl ?? ""} ${test.aim_value ?? test.target_value ?? ""} ${test.usl ?? ""} ${test.result ?? "Pending"} ${test.evaluation}`} sortOptions={[["Attribute", (test) => `${test.code} · ${test.name}`], ["Unit", (test) => test.uom || ""], ["Minimum", (test) => test.lsl], ["Aim / Required", (test) => test.aim_value ?? test.target_value], ["Maximum", (test) => test.usl], ["Actual", (test) => test.result ?? "Pending"], ["Evaluation", (test) => test.evaluation]]} exportName="quality-specification-vs-actual">
            {(gridRows) => <div className="tablewrap"><FilterableTable className="comparisonTable"><thead><tr><th>Attribute</th><th>Unit</th><th>Minimum</th><th>Aim / Required</th><th>Maximum</th><th>Actual</th><th>Evaluation</th></tr></thead><tbody>{gridRows.map((test: any) => <tr className={test.evaluation === "FAIL" ? "comparisonFail" : test.evaluation === "PASS" ? "comparisonPass" : "comparisonPending"} key={test.specification_attribute_id}><td><b>{test.code}</b><br/><small>{test.name}</small></td><td>{test.uom || "—"}</td><td>{test.lsl ?? "—"}</td><td>{test.aim_value ?? test.target_value ?? "—"}</td><td>{test.usl ?? "—"}</td><td className="actualValue">{test.result ?? "Pending"}</td><td><Badge>{test.evaluation}</Badge></td></tr>)}</tbody></FilterableTable>{!gridRows.length && <div className="empty">No quality attributes are available for comparison.</div>}</div>}
            </DataGrid>
            <div className="actions"><button type="button" onClick={() => setComparisonOpen(false)}>Close</button></div>
          </div>
        </div>
      )}
      {workbenchOpen&&sample&&<LaboratoryWorkbench sample={sample} receipt={r} tests={tests} setTests={setTests} save={()=>saveTests(sample.id)} submit={async()=>{const result=await act(`/samples/${sample.id}/results/submit`);if(result!==null)await openTests(sample);return result}} close={()=>setWorkbenchOpen(false)}/>}

    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
