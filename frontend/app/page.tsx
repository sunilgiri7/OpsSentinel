"use client";
import {useCallback, useEffect, useState} from "react";
import {directoryPermissions, type DirectoryPermissions} from "../lib/directory";
import {Brand, Dialog, Icon} from "./chrome";
import type {FormEvent} from "react";

type Workspace = {id: string; name: string};
type Item = Workspace & {external_id: string; aliases: string[]; archived_at: string | null; version: string; [key: string]: unknown};
type List<T> = {items: T[]; next_cursor: string | null};
type Session = {authenticated: boolean; username?: string; workspace?: string; csrf_token: string};
const fields: Record<string, string[]> = {
  sites: ["timezone"], vendors: [], assets: ["site_id", "equipment_type", "serial"], contacts: ["vendor_id", "email"],
};
const optional = new Set(["external_id", "aliases", "serial"]);
const labels: Record<string,string> = {site_id: "Site", vendor_id: "Vendor", external_id: "External ID", aliases: "Aliases (separate with |)", timezone: "Time zone", equipment_type: "Equipment type"};
const label = (field:string) => labels[field] ?? field.replace(/^./, s=>s.toUpperCase());
const form = (e: FormEvent<HTMLFormElement>) => { e.preventDefault(); return Object.fromEntries(new FormData(e.currentTarget)); };

async function api<T>(path: string, method = "GET", data?: object, key?: string): Promise<T> {
  const headers = new Headers();
  if (method !== "GET") {
    const token = document.cookie.split("; ").find(v=>v.startsWith("csrftoken="))?.slice(10);
    if (token) headers.set("X-CSRFToken", token);
    if (!(data instanceof FormData)) headers.set("Content-Type","application/json");
    if (key) headers.set("Idempotency-Key",key);
  }
  const response = await fetch("/api/v1/" + path, {method, headers, cache:"no-store",
    body: data instanceof FormData ? data : data && JSON.stringify(data)});
  if (response.status === 401) { window.location.reload(); throw Error("Session expired."); }
  const result = await response.json();
  if (!response.ok) throw Error(result.message || "Request failed.");
  return result;
}
async function all<T>(path: string) {
  const items:T[] = [];
  let cursor: string|null = null;
  do {
    const result: List<T> = await api(path + "?limit=100" + (cursor ? "&cursor="+cursor : ""));
    items.push(...result.items); cursor = result.next_cursor;
  } while (cursor);
  return items;
}
function useAction() {
  const [error, setError] = useState(""); const [busy, setBusy] = useState(false);
  async function run(fn:()=>Promise<void>) {
    setBusy(true); setError("");
    try {await fn();} catch(e) {setError(e instanceof Error ? e.message : "Request failed.");}
    finally {setBusy(false);}
  }
  return {busy, run, feedback: <div role="status">{busy ? "Working…" : error}</div>};
}
export default function Home() {
  const [session,setSession]=useState<Session>(); const [spaces,setSpaces]=useState<Workspace[]>([]);
  const [creating,setCreating]=useState(false);
  const {run,busy,feedback}=useAction();
  const load=useCallback(async()=>{
    const s=await api<Session>("me");
    const w=s.authenticated ? await all<Workspace>("workspaces") : [];
    setSpaces(w); setSession(s);
  },[]);
  useEffect(()=>{void run(load);},[load]);
  const selected=spaces.find(space=>space.id===session?.workspace);
  const setup=!session?.authenticated || creating || !selected;
  const signOut=()=>run(async()=>{await api("logout","POST",{});location.reload();});
  const switcher=spaces.length>0 && <label className="switcher"><span>Workspace</span>
    <select aria-label="Workspace" value={session?.workspace||""} disabled={busy} onChange={e=>{
      const id=e.target.value;void run(async()=>{await api("workspaces/"+id+"/switch","POST",{});await load();setCreating(false);});
    }}><option value="" disabled>Select workspace</option>{spaces.map(w=><option key={w.id} value={w.id}>{w.name}</option>)}</select></label>;
  if(setup) return <main className="entry">
    <aside className="art-panel"><Brand/><div className="art-caption"><span className="caption-rule"/>Facility operations</div></aside>
    <div className="entry-main"><div className="entry-top"><span>Workspace access</span>{session?.authenticated &&
      <button className="quiet" disabled={busy} onClick={signOut}>Sign out <Icon name="exit" size={15}/></button>}</div>
    <div className="entry-content">{!session ? <>{feedback}<button disabled={busy} onClick={()=>run(load)}>Reload workspace</button></> :
      !session.authenticated ? <form className="entry-form" onSubmit={e=>{const data=form(e);void run(async()=>{await api("login","POST",data);await load();});}}>
        <span className="feature-icon"><Icon name="lock" size={24}/></span><h1>Sign in</h1><p className="intro">Open your facilities workspace.</p>
        <label>Username<input name="username" autoComplete="username" required/></label>
        <label>Password<input name="password" type="password" autoComplete="current-password" required/></label>
        {feedback}<button className="primary wide" disabled={busy}>Sign in <Icon name="arrow"/></button>
      </form> : <>{switcher && <div className="entry-switch">{switcher}</div>}
        <form className="entry-form" onSubmit={e=>{const data=form(e);void run(async()=>{
          await api("workspaces","POST",data);await load();setCreating(false);
        });}}><span className="feature-icon"><Icon name="workspace" size={24}/></span><h1>Create workspace</h1>
        <p className="intro">Choose a name and regional defaults for your facilities team.</p>
        <label>Name<input name="name" placeholder="e.g. North Campus" autoComplete="organization" required/></label>
        <div className="field-pair"><label>Time zone<input name="timezone" list="zone-options" defaultValue={Intl.DateTimeFormat().resolvedOptions().timeZone} required/></label>
        <label>Currency<input name="currency" list="currency-options" placeholder="e.g. INR" maxLength={3} pattern="[A-Z]{3}" required onInput={e=>{e.currentTarget.value=e.currentTarget.value.toUpperCase();}}/></label></div>
        <datalist id="zone-options">{Intl.supportedValuesOf("timeZone").concat("UTC").map(v=><option key={v} value={v}/>)}</datalist>
        <datalist id="currency-options">{Intl.supportedValuesOf("currency").map(v=><option key={v} value={v}/>)}</datalist>
        {feedback}<button className="primary wide" disabled={busy}>Create workspace <Icon name="arrow"/></button>
        {selected && <button type="button" className="quiet" onClick={()=>setCreating(false)}>Back to workspace</button>}
        </form></>}</div></div></main>;
  return <Directory workspace={selected.id} key={selected.id} base={"workspaces/"+selected.id+"/"} name={selected.name}
    account={session?.username||""} switcher={switcher} create={()=>setCreating(true)} signOut={signOut} feedback={feedback}/>;
}
type ShellProps={base:string;workspace:string;name:string;account:string;switcher:React.ReactNode;create:()=>void;signOut:()=>void;feedback:React.ReactNode};
function Directory({base,workspace,name,account,switcher,create,signOut,feedback:sessionFeedback}:ShellProps) {
  const [kind,setKind]=useState("sites");
  const [access,setAccess]=useState<DirectoryPermissions>();
  const {run,feedback}=useAction();
  const load=()=>run(async()=>setAccess(await directoryPermissions(workspace)));
  useEffect(()=>{void load();},[base]);
  const navButton=(k:string,title:string)=><button key={k} aria-pressed={kind===k} onClick={()=>setKind(k)}><Icon name={k}/>{title}</button>;
  return <div className="shell"><a className="skip" href="#work-area">Skip to content</a><aside className="rail"><Brand/>
    <div className="rail-scope">{switcher}<button className="rail-create" onClick={create}><Icon name="plus" size={15}/>New workspace</button></div>
    {access && <nav aria-label="Workspace navigation"><p>Directory</p>{Object.keys(fields).filter(k=>access.all_sites || k==="sites" || k==="assets").map(k=>navButton(k,label(k)))}
    <p>Administration</p>{navButton("settings","Workspace settings")}{access.team&&navButton("team","Team access")}</nav>}
    <div className="profile"><span className="avatar">{account.slice(0,1).toUpperCase()}</span><strong>{account}</strong><button aria-label="Sign out" title="Sign out" onClick={signOut}><Icon name="exit"/></button></div>
    </aside><main id="work-area" className="work-area"><header className="crumb"><Icon name="workspace" size={15}/><span>{name}</span><i>/</i>{fields[kind]?"Directory":"Administration"}<i>/</i><b>{label(kind)}</b></header>
    <div className="work-content">{sessionFeedback}{feedback}{!access ? <button onClick={load}>Reload directory access</button> :
      fields[kind] ? <Records key={kind} base={base} kind={kind} manage={access.manage} canExport={access.export}/> :
      <WorkspaceTools key={kind} base={base} manage={access.manage} owner={access.team} section={kind}/>}</div></main></div>;
}
function Records({base,kind,manage,canExport}:{base:string;kind:string;manage:boolean;canExport:boolean}) {
  const [items,setItems]=useState<Item[]>([]), [parents,setParents]=useState<Workspace[]>([]);
  const [query,setQuery]=useState(""),[archived,setArchived]=useState(false),[cursor,setCursor]=useState<string|null>(null);
  const [site,setSite]=useState("");
  const [editing,setEditing]=useState<Item|"new"|null>(null),[revision,setRevision]=useState(0);
  const [loading,setLoading]=useState(true),[failure,setFailure]=useState("");
  const {busy,run,feedback}=useAction();
  const path=base+kind;
  const suffix="?archived="+Number(archived)+"&q="+encodeURIComponent(query)+(site?"&site_id="+site:"");
  useEffect(()=>{
    let alive=true;setLoading(true);setItems([]);setFailure("");setCursor(null);
    Promise.all([api<List<Item>>(path+suffix),kind==="assets" || kind==="contacts" ? all<Workspace>(base+(kind==="assets"?"sites":"vendors")):Promise.resolve([])])
    .then(([r,p])=>{if(alive){setItems(r.items);setParents(p);setCursor(r.next_cursor);}})
    .catch(e=>{if(alive)setFailure(e.message);}).finally(()=>{if(alive)setLoading(false);});return ()=>{alive=false;};
  },[base,kind,path,suffix,revision]);
  const record=editing && editing!=="new" ? editing:null;
  const descriptions:Record<string,string>={sites:"Locations in your workspace and their operating time zones.",assets:"Equipment registered across your authorized sites.",vendors:"Service providers in your workspace.",contacts:"Contact details for your service providers."};
  return <section className="directory"><div className="page-heading"><div><span className="overline">Workspace directory</span><h1>{label(kind)}</h1><p>{descriptions[kind]}</p></div>
    {manage && <button className="primary" onClick={()=>setEditing("new")}><Icon name="plus"/>Add record</button>}</div>
    {!editing && feedback}<div className="directory-card"><div className="filters">
    <label className="search"><Icon name="search"/><span className="sr-only">Search {kind}</span><input placeholder={"Search "+kind+"…"} type="search" value={query} disabled={busy} onChange={e=>setQuery(e.target.value)}/></label>
    {kind==="assets" && <label><span className="sr-only">Filter by site</span><select value={site} disabled={busy} onChange={e=>setSite(e.target.value)}><option value="">All authorized sites</option>{parents.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select></label>}
    <label className="check"><input type="checkbox" checked={archived} disabled={busy} onChange={e=>setArchived(e.target.checked)}/>Include archived</label></div>
    {loading ? <p role="status" className="empty">Loading directory…</p> : failure ? <p role="alert" className="empty">{failure} <button onClick={()=>setRevision(r=>r+1)}>Retry</button></p> :
    items.length ? <><div aria-hidden="true" className="row-head"><span>Record</span><span>External ID</span><span>Status</span></div>
    <ul className="records">{items.map(i=><li key={i.id}><div className="record-line"><div className="record-name"><span className="record-icon"><Icon name={kind}/></span><strong>{i.name}</strong></div>
    <span className="identifier">{i.external_id||"—"}</span><span className={"state "+(i.archived_at?"archived":"")}>{i.archived_at?"Archived":"Active"}</span>
    {manage && !i.archived_at && <button className="quiet" onClick={()=>setEditing(i)}><Icon name="edit" size={14}/>Edit</button>}</div>
    <details className="detail-row"><summary>Details</summary><dl>{Object.entries(i).filter(([k])=>k!=="version").map(([k,v])=><div key={k}><dt>{label(k)}</dt><dd>{Array.isArray(v)?v.join(", ")||"—":String(v??"—")}</dd></div>)}</dl></details></li>)}</ul></> :
    <div className="empty"><span className="empty-icon"><Icon name={kind} size={30}/></span>
      <h2>{query?"No matching records.":"No records in this scope."}</h2>
      <p>{query?"Try another name, alias, or external ID.":manage?"Add a record or import your existing directory below.":"Records appear here when assigned to your scope."}</p></div>}
    {cursor && <button disabled={busy} onClick={()=>run(async()=>{const r=await api<List<Item>>(path+suffix+"&cursor="+cursor);setItems(old=>[...old,...r.items]);setCursor(r.next_cursor);})}>Load more</button>}
    <div className="card-foot"><span><Icon name={kind} size={15}/>{label(kind)} directory</span>{canExport && <a href={"/api/v1/"+path+"/export.csv"+suffix}><Icon name="download" size={15}/>Export CSV</a>}</div></div>
    {editing && <Dialog title={record?"Edit record":"Add record"} close={()=>setEditing(null)}><form key={record?.id||"new"} onSubmit={e=>{const data=form(e);void run(async()=>{
      await api(path+(record?"/"+record.id:""),record?"PATCH":"POST",{...data,aliases:String(data.aliases).split("|").filter(Boolean),...(record?{version:record.version}:{})});
      setEditing(null);setRevision(r=>r+1);
    });}}><h2>{record?"Edit record":"Add record"}</h2>{["name","external_id","aliases",...fields[kind]].map(k=>
      <label key={k}>{label(k)}{k==="site_id"||k==="vendor_id"?<select name={k} required defaultValue={String(record?.[k]||"")}><option value="">Select {label(k)}</option>
      {parents.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select>:<input name={k} required={!optional.has(k)} defaultValue={k==="aliases"?record?.aliases.join("|"):String(record?.[k]||"")}/>}</label>)}
      {feedback}<div className="bar"><button className="primary" disabled={busy}>Save record</button><button type="button" onClick={()=>setEditing(null)}>Cancel</button>
      {record && <button type="button" disabled={busy} onClick={()=>{if(confirm("Archive "+record.name+"?"))void run(async()=>{
        await api(path+"/"+record.id+"/archive","POST",{version:record.version});setEditing(null);setRevision(r=>r+1);
      });}}>Archive</button>}</div></form></Dialog>}

    {manage && <ImportPanel base={base} kind={kind} refresh={()=>setRevision(r=>r+1)}/>}</section>;
}
type Preview={id:string;rows:{row:number;action:string;values:Record<string,unknown>}[];errors:{row:number;message:string}[]};
function ImportPanel({base,kind,refresh}:{base:string;kind:string;refresh:()=>void}){
  const [history,setHistory]=useState<{id:string;kind:string;committed_at:string|null;created_at:string}[]>();
  const [preview,setPreview]=useState<Preview|null>(null),[message,setMessage]=useState("");
  const {busy,run,feedback}=useAction();
  return <details className="import-panel"><summary><span className="feature-icon small"><Icon name="upload"/></span><span>Import {kind}<small>Upload a CSV or Excel workbook</small></span><Icon name="down"/></summary><a href={"/api/v1/"+base+kind+"/template.csv"}>Download CSV template</a><form onChange={()=>{setPreview(null);setMessage("");}} onSubmit={e=>{
    e.preventDefault();const data=new FormData(e.currentTarget);data.set("kind",kind);setPreview(null);
    void run(async()=>setPreview(await api<Preview>(base+"imports/preview","POST",data)));
  }}><label>CSV or XLSX file<input name="file" type="file" accept=".csv,.xlsx" required/></label>
  <label>Existing external IDs<select name="duplicates"><option value="create">Report duplicates</option><option value="skip">Skip</option><option value="update">Update</option></select></label>
  <label>CSV delimiter<select name="delimiter"><option value=",">Comma</option><option value=";">Semicolon</option><option value={"\t"}>Tab</option></select></label>
  <label>Worksheet (defaults to first sheet)<input name="sheet"/></label>
  <label>Column mapping (optional JSON object from field to header)<input name="mapping" placeholder='{"external_id":"Equipment ID"}'/></label>
  <small>Fields: {["name","external_id","aliases",...fields[kind]].join(", ")}. Parent fields use registry UUIDs.</small>
  <button disabled={busy}>Preview import</button></form>{feedback}
  {preview && <><h3>Preview</h3><p>{preview.rows.length} valid rows · {preview.errors.length} errors</p>
  <ol>{preview.errors.map(e=><li key={e.row}>Row {e.row}: {e.message}</li>)}</ol>
  <ul>{preview.rows.map(r=><li key={r.row}>Row {r.row} · {r.action} · {String(r.values.name||r.values.external_id)}</li>)}</ul>
  <button disabled={busy||Boolean(preview.errors.length)} onClick={()=>run(async()=>{
    await api(base+"imports/"+preview.id+"/commit","POST",{},preview.id);
    setMessage("Import committed.");setPreview(null);refresh();
  })}>Commit import</button></>}<p role="status">{message}</p><button onClick={()=>run(async()=>setHistory(await all(base+"imports")))}>Load import history</button>{history && <ul>{history.filter(r=>r.kind===kind).map(r=><li key={r.id}>{new Date(r.created_at).toLocaleString()} · {r.committed_at?"Committed":"Preview"}</li>)}</ul>}</details>;
}

type Defaults={currency:string;timezone:string;locale:string;working_calendar:object;notification_policy:object};
type Member={id:string;user__username:string;role:string;active:boolean;all_sites:boolean};
function WorkspaceTools({base,manage,owner,section}:{base:string;manage:boolean;owner:boolean;section:string}){
  const [defaults,setDefaults]=useState<Defaults>();
  const [members,setMembers]=useState<Member[]>([]);
  const [sites,setSites]=useState<Workspace[]>([]);
  const [scoped,setScoped]=useState(false);
  const [token,setToken]=useState("");
  const [notice,setNotice]=useState("");
  const [revision,setRevision]=useState(0);
  const {run,busy,feedback}=useAction();
  const team=section==="team" && owner;
  useEffect(()=>{void run(async()=>{
    if(team){const [m,s]=await Promise.all([all<Member>(base+"team"),all<Workspace>(base+"sites")]);setMembers(m);setSites(s);}
    else setDefaults(await api(base+"settings"));
  });},[base,team,revision]);
  return <section><div className="page-heading"><div><span className="overline">Administration</span>
    <h1>{team?"Team access":"Workspace settings"}</h1><p>{team?"Manage workspace memberships and invitations.":"Regional defaults, working days, and notification preferences."}</p></div></div>
    {feedback}<p role="status">{notice}</p>
    {!team && defaults && <form className="surface settings-form" key={JSON.stringify(defaults)} onSubmit={e=>{
      const data=form(e);void run(async()=>{setNotice("");setDefaults(await api(base+"settings","POST",{...data,
        working_calendar:JSON.parse(String(data.working_calendar)),notification_policy:JSON.parse(String(data.notification_policy))}));setNotice("Workspace settings saved.");});
    }}><h2>Regional preferences</h2><div className="field-pair">{(["timezone","currency","locale"] as const).map(k=>
      <label key={k}>{label(k)}<input name={k} readOnly={!manage} defaultValue={defaults[k]}/></label>)}</div>
      <details className="advanced"><summary>Calendar &amp; notifications</summary>
        {(["working_calendar","notification_policy"] as const).map(k=><label key={k}>{label(k)} (JSON)<textarea name={k} rows={4} readOnly={!manage} defaultValue={JSON.stringify(defaults[k],null,2)}/></label>)}</details>
      {manage && <button className="primary" disabled={busy}>Save settings</button>}</form>}
    {team && <div className="team-grid"><div className="surface"><h2>Members</h2><ul className="members">{members.map(m=><li key={m.id}>
      <span className="avatar">{m.user__username[0]?.toUpperCase()}</span><span><b>{m.user__username}</b><small>{label(m.role)} · {m.active?"Active":"Disabled"}</small></span>
      {m.active && <button className="quiet" disabled={busy} onClick={()=>{if(confirm("Disable this role?"))void run(async()=>{
        await api(base+"memberships/"+m.id+"/disable","POST",{});setMembers(await all(base+"team"));
      });}}>Disable role</button>}</li>)}</ul></div>
      <form className="surface" onSubmit={e=>{e.preventDefault();const d=new FormData(e.currentTarget);void run(async()=>{
        setToken("");const result=await api<{local_token:string}>(base+"invites","POST",{email:d.get("email"),role:d.get("role"),all_sites:!scoped,site_ids:scoped?d.getAll("sites"):[]});setToken(result.local_token);
      });}}><span className="feature-icon"><Icon name="team"/></span><h2>Invite member</h2><label>Email<input name="email" type="email" placeholder="name@company.com" required/></label>
      <label>Role<select name="role">{["viewer","auditor","verifier","fm","finance","admin","owner"].map(r=><option key={r} value={r}>{label(r)}</option>)}</select></label>
      <label>Site access<select value={scoped?"selected":"all"} onChange={e=>setScoped(e.target.value==="selected")}><option value="all">All sites</option><option value="selected">Selected sites</option></select></label>
      {scoped && <label>Sites<select name="sites" multiple required>{sites.map(s=><option key={s.id} value={s.id}>{s.name}</option>)}</select></label>}
      <button className="primary" disabled={busy}>Create local invitation</button>{token && <label>Local invitation token<input readOnly value={token} onFocus={e=>e.currentTarget.select()}/></label>}</form></div>}
    {!busy && !defaults && !team && <button onClick={()=>setRevision(r=>r+1)}>Reload settings</button>}
  </section>;
}
