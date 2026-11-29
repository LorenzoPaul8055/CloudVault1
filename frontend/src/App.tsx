import { useEffect, useMemo, useRef, useState } from "react";
import type { DragEvent, FormEvent } from "react";
import {
  ChevronRight, Clock3, Cloud, Copy,
  Database, Download, FileArchive, FileImage, FileText, Folder,
  FolderOpen, FolderPlus, HardDrive, LayoutGrid, List,
  LoaderCircle, LogOut, Menu, MoveRight,
  Pencil, RefreshCw, Search, Share2, ShieldCheck, Trash2,
  Upload, Users, X,
} from "lucide-react";
import { api, downloadFile } from "./api";
import type {
  CloudFile, FolderContents, FolderInfo, FolderNode, LoginResponse,
  PublicShareInfo, ShareLinkResponse, ShareRecord, StorageStats,
} from "./types";

type View = "drive" | "recent" | "received" | "shared";
type Modal = { kind: "create" | "rename" | "move-file" | "move-folder" | "share"; folder?: FolderInfo; file?: CloudFile } | null;
type Session = { email: string; token: string };
const MAX_UPLOAD_BYTES = 10 * 1024 * 1024;

function readableError(error: unknown): string {
  return error instanceof Error ? error.message : "Something went wrong";
}
function bytesLabel(value: number): string {
  if (value < 1024) return `${value} B`;
  const units = ["KB", "MB", "GB", "TB"];
  let size = value / 1024;
  let index = 0;
  while (size >= 1024 && index < units.length - 1) { size /= 1024; index++; }
  return `${size.toFixed(1)} ${units[index]}`;
}
function flattenTree(nodes: FolderNode[]): FolderInfo[] {
  return nodes.flatMap(node => [
    { id: node.id, name: node.name, parent_id: node.parent_id },
    ...flattenTree(node.children),
  ]);
}
function fileIcon(filename: string) {
  const ext = filename.split(".").pop()?.toLowerCase();
  if (["jpg", "jpeg", "png", "webp"].includes(ext || "")) return <FileImage size={22} />;
  if (["zip", "rar"].includes(ext || "")) return <FileArchive size={22} />;
  return <FileText size={22} />;
}

function PublicSharePage({ token }: { token: string }) {
  const [info, setInfo] = useState<PublicShareInfo | null>(null);
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  useEffect(() => {
    api<PublicShareInfo>(`/public/shares/${encodeURIComponent(token)}`)
      .then(setInfo).catch(error => setError(readableError(error)));
  }, [token]);
  async function handleDownload(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(""); setNotice("");
    try {
      await downloadFile(
        `/public/shares/${encodeURIComponent(token)}/download`,
        info?.filename || "shared-file",
        undefined,
        { password: info?.password_required ? password : null },
      );
      setNotice("Download started.");
      try {
        const updated = await api<PublicShareInfo>(`/public/shares/${encodeURIComponent(token)}`);
        setInfo(updated);
      } catch {
        // A successful last download may exhaust the link.
        setInfo(previous => previous ? { ...previous, downloads_remaining: 0 } : previous);
      }
    } catch (err) { setError(readableError(err)); }
    finally { setBusy(false); }
  }
  return <main className="flex min-h-screen items-center justify-center bg-slate-950 p-5">
    <div className="w-full max-w-md rounded-3xl bg-white p-8 shadow-2xl">
      <div className="mb-6 flex items-center gap-3 text-blue-600"><Cloud size={29}/><span className="text-2xl font-bold text-slate-900">CloudVault</span></div>
      <h1 className="text-2xl font-bold text-slate-900">Shared file</h1>
      <p className="mt-2 text-sm text-slate-500">This link uses CloudVault's secure sharing API.</p>
      {error && <p role="alert" className="mt-5 rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p>}
      {notice && <p role="status" className="mt-5 rounded-lg bg-green-50 p-3 text-sm text-green-700">{notice}</p>}
      {info && <form onSubmit={handleDownload} className="mt-6 space-y-4">
        <p className="rounded-xl bg-slate-50 p-3 text-sm text-slate-600">{info.filename || "Password-protected file"} • {info.downloads_remaining} downloads remaining</p>
        {info.password_required && <label className="block text-sm font-medium text-slate-700">Sharing password
          <input type="password" required value={password} onChange={e => setPassword(e.target.value)} className="mt-2 w-full rounded-xl border border-slate-200 p-3 outline-none focus:border-blue-500" />
        </label>}
        <button disabled={busy || info.downloads_remaining === 0} className="flex w-full items-center justify-center gap-2 rounded-xl bg-blue-600 p-3 font-semibold text-white hover:bg-blue-700 disabled:opacity-50">
          {busy ? <LoaderCircle className="animate-spin" size={19}/> : <Download size={19}/>} Download file
        </button>
      </form>}
      <p className="mt-5 text-xs text-slate-400">Links work across devices only after the frontend and backend are publicly deployed with HTTPS.</p>
    </div>
  </main>;
}

export default function App() {
  const shareToken = window.location.pathname.startsWith("/share/")
    ? window.location.pathname.slice("/share/".length).split("/")[0]
    : "";

  const [session, setSession] = useState<Session | null>(null);
  const [authMode, setAuthMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [view, setView] = useState<View>("drive");
  const [currentFolder, setCurrentFolder] = useState<number | null>(null);
  const [contents, setContents] = useState<FolderContents | null>(null);
  const [files, setFiles] = useState<CloudFile[]>([]);
  const [tree, setTree] = useState<FolderNode[]>([]);
  const [stats, setStats] = useState<StorageStats | null>(null);
  const [shared, setShared] = useState<ShareRecord[]>([]);
  const [received, setReceived] = useState<ShareRecord[]>([]);
  const [search, setSearch] = useState("");
  const [layout, setLayout] = useState<"grid" | "list">("grid");
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [modal, setModal] = useState<Modal>(null);
  const [nameInput, setNameInput] = useState("");
  const [destination, setDestination] = useState("root");
  const [shareMode, setShareMode] = useState<"link" | "user">("link");
  const [sharePassword, setSharePassword] = useState("");
  const [recipient, setRecipient] = useState("");
  const [expiryHours, setExpiryHours] = useState(24);
  const [maxDownloads, setMaxDownloads] = useState(10);
  const [newShareLink, setNewShareLink] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const inputFile = useRef<HTMLInputElement>(null);

  const flatFolders = useMemo(() => flattenTree(tree), [tree]);
  const folderById = useMemo(() => new Map(flatFolders.map(folder => [folder.id, folder])), [flatFolders]);
  const crumbs = useMemo(() => {
    const path: FolderInfo[] = [];
    const visited = new Set<number>();
    let id = currentFolder;
    while (id !== null && folderById.has(id) && !visited.has(id)) {
      visited.add(id);
      const folder = folderById.get(id)!;
      path.unshift(folder);
      id = folder.parent_id;
    }
    return path;
  }, [currentFolder, folderById]);

  async function refreshData(accessToken: string) {
    const [fileResult, treeResult, statsResult, sharedResult, receivedResult] = await Promise.allSettled([
      api<CloudFile[]>("/files/my-files", accessToken),
      api<FolderNode[]>("/folders/tree", accessToken),
      api<StorageStats>("/dashboard/stats", accessToken),
      api<ShareRecord[]>("/shares/mine", accessToken),
      api<ShareRecord[]>("/shares/received", accessToken),
    ]);
    if (fileResult.status === "fulfilled") setFiles(fileResult.value);
    if (treeResult.status === "fulfilled") setTree(treeResult.value);
    if (statsResult.status === "fulfilled") setStats(statsResult.value);
    if (sharedResult.status === "fulfilled") setShared(sharedResult.value);
    if (receivedResult.status === "fulfilled") setReceived(receivedResult.value);
    if (fileResult.status === "rejected") throw fileResult.reason;
    if (treeResult.status === "rejected") throw treeResult.reason;
  }

  async function loadContents(accessToken: string, folderId: number | null) {
    setLoading(true);
    try {
      const path = folderId === null ? "/folders/root" : `/folders/${folderId}/contents`;
      const result = await api<FolderContents>(path, accessToken);
      setContents(result);
    } catch (err) { setError(readableError(err)); }
    finally { setLoading(false); }
  }

  useEffect(() => {
    if (!session) return;
    refreshData(session.token).catch(err => setError(readableError(err)));
  }, [session]);
  useEffect(() => {
    if (session && view === "drive") void loadContents(session.token, currentFolder);
  }, [session, view, currentFolder]);

  async function handleAuth(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(""); setNotice("");
    try {
      if (authMode === "register") {
        await api("/auth/register", undefined, { method: "POST", body: JSON.stringify({ username, email, password }) });
        setAuthMode("login"); setPassword(""); setNotice("Account created. Sign in to continue.");
      } else {
        const result = await api<LoginResponse>("/auth/login", undefined, { method: "POST", body: JSON.stringify({ email, password }) });
        setSession({ email, token: result.access_token }); setPassword("");
      }
    } catch (err) { setError(readableError(err)); }
    finally { setBusy(false); }
  }

  function navigateFolder(id: number | null) {
    setSearch(""); setView("drive"); setCurrentFolder(id); setSidebarOpen(false);
  }
  function navigateView(next: View) {
    setSearch(""); setView(next); setSidebarOpen(false);
  }

  async function afterMutation(message: string) {
    if (!session) return;
    await refreshData(session.token);
    if (view === "drive") await loadContents(session.token, currentFolder);
    setNotice(message);
  }

  async function uploadFiles(selected: File[]) {
    if (!session || !selected.length) return;
    setUploading(true); setError(""); setNotice("");
    let uploaded = 0;
    try {
      for (const file of selected) {
        if (file.size > MAX_UPLOAD_BYTES) throw new Error(`${file.name} exceeds 10 MB.`);
        const form = new FormData(); form.append("file", file);
        const folderParam = view === "drive" && currentFolder !== null ? `?folder_id=${currentFolder}` : "";
        await api(`/files/upload${folderParam}`, session.token, { method: "POST", body: form });
        uploaded++;
      }
      await afterMutation(`${uploaded} file${uploaded === 1 ? "" : "s"} uploaded successfully.`);
    } catch (err) {
      setError(`${readableError(err)}${uploaded ? ` (${uploaded} uploaded before the error.)` : ""}`);
      await refreshData(session.token);
      if (view === "drive") await loadContents(session.token, currentFolder);
    } finally { setUploading(false); }
  }

  function openModal(next: NonNullable<Modal>) {
    setModal(next); setError(""); setNewShareLink(""); setNameInput(next.folder?.name || "");
    setDestination("root"); setShareMode("link"); setSharePassword(""); setRecipient("");
    setExpiryHours(24); setMaxDownloads(10);
  }
  async function submitModal(event: FormEvent) {
    event.preventDefault();
    if (!modal || !session) return;
    setBusy(true); setError("");
    try {
      if (modal.kind === "create") {
        await api("/folders", session.token, { method: "POST", body: JSON.stringify({ name: nameInput, parent_id: currentFolder }) });
        setModal(null); await afterMutation("Folder created.");
      } else if (modal.kind === "rename" && modal.folder) {
        await api(`/folders/${modal.folder.id}/rename`, session.token, { method: "PATCH", body: JSON.stringify({ name: nameInput }) });
        setModal(null); await afterMutation("Folder renamed.");
      } else if (modal.kind === "move-file" && modal.file) {
        await api(`/files/${modal.file.id}/move`, session.token, { method: "PATCH", body: JSON.stringify({ folder_id: destination === "root" ? null : Number(destination) }) });
        setModal(null); await afterMutation("File moved.");
      } else if (modal.kind === "move-folder" && modal.folder) {
        await api(`/folders/${modal.folder.id}/move`, session.token, { method: "PATCH", body: JSON.stringify({ parent_id: destination === "root" ? null : Number(destination) }) });
        setModal(null); await afterMutation("Folder moved.");
      } else if (modal.kind === "share" && modal.file) {
        if (shareMode === "link") {
          const result = await api<ShareLinkResponse>("/shares/links", session.token, { method: "POST", body: JSON.stringify({ file_id: modal.file.id, password: sharePassword || null, expires_in_hours: expiryHours, max_downloads: maxDownloads }) });
          setNewShareLink(`${window.location.origin}/share/${result.share_token}`);
          await refreshData(session.token);
          setNotice("Link created. Copy it now; the secret token cannot be retrieved later.");
        } else {
          await api("/shares/users", session.token, { method: "POST", body: JSON.stringify({ file_id: modal.file.id, recipient_email: recipient, expires_in_hours: expiryHours, max_downloads: maxDownloads }) });
          setModal(null); await afterMutation("File shared with registered user.");
        }
      }
    } catch (err) { setError(readableError(err)); }
    finally { setBusy(false); }
  }

  async function removeFile(file: CloudFile) {
    if (!session || !window.confirm(`Permanently delete ${file.filename}? This cannot be undone.`)) return;
    setError("");
    try {
      await api(`/files/${file.id}`, session.token, { method: "DELETE" });
      await afterMutation("File deleted.");
    } catch (err) { setError(readableError(err)); }
  }
  async function removeFolder(folder: FolderInfo) {
    if (!session || !window.confirm(`Delete empty folder ${folder.name}?`)) return;
    setError("");
    try {
      await api(`/folders/${folder.id}`, session.token, { method: "DELETE" });
      await afterMutation("Empty folder deleted.");
    } catch (err) { setError(readableError(err)); }
  }
  async function revokeShare(share: ShareRecord) {
    if (!session || !window.confirm(`Revoke share #${share.id}?`)) return;
    setError("");
    try {
      await api(`/shares/${share.id}`, session.token, { method: "DELETE" });
      await afterMutation("Sharing access revoked.");
    } catch (err) { setError(readableError(err)); }
  }
  async function download(path: string, filename: string) {
    setError("");
    try { await downloadFile(path, filename, session?.token); }
    catch (err) { setError(readableError(err)); }
  }
  async function copyLink() {
    try { await navigator.clipboard.writeText(newShareLink); setNotice("Link copied."); }
    catch { setError("Clipboard access failed. Select and copy the link manually."); }
  }

  const filteredFolders = useMemo(() => {
    if (search.trim()) return flatFolders.filter(x => x.name.toLowerCase().includes(search.toLowerCase()));
    return view === "drive" ? contents?.folders || [] : [];
  }, [search, flatFolders, view, contents]);
  const filteredFiles = useMemo(() => {
    if (search.trim()) return files.filter(x => x.filename.toLowerCase().includes(search.toLowerCase()));
    if (view === "drive") return (contents?.files || []).map(item => files.find(f => f.id === item.id) || item);
    if (view === "recent") return [...files].sort((a, b) => b.id - a.id).slice(0, 30);
    return [];
  }, [search, files, view, contents]);

  if (shareToken) return <PublicSharePage token={shareToken} />;

  if (!session) return <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-slate-950 via-blue-950 to-slate-900 p-5">
    <div className="w-full max-w-md rounded-3xl bg-white p-8 shadow-2xl sm:p-10">
      <div className="mb-8 flex items-center gap-3"><span className="rounded-xl bg-blue-600 p-3 text-white"><Cloud size={28}/></span><span className="text-2xl font-bold text-slate-900">CloudVault</span></div>
      <h1 className="text-3xl font-bold tracking-tight text-slate-900">{authMode === "login" ? "Welcome back" : "Create your account"}</h1>
      <p className="mt-2 text-slate-500">Your secure cloud file manager.</p>
      {error && <div role="alert" className="mt-5 rounded-xl bg-red-50 p-3 text-sm text-red-700">{error}</div>}
      {notice && <div role="status" className="mt-5 rounded-xl bg-green-50 p-3 text-sm text-green-700">{notice}</div>}
      <form className="mt-7 space-y-4" onSubmit={handleAuth}>
        {authMode === "register" && <label className="block text-sm font-semibold text-slate-700">Username<input required minLength={3} value={username} onChange={e => setUsername(e.target.value)} className="mt-2 w-full rounded-xl border border-slate-200 px-4 py-3 outline-none focus:border-blue-500" placeholder="Choose a username" /></label>}
        <label className="block text-sm font-semibold text-slate-700">Email<input type="email" required value={email} onChange={e => setEmail(e.target.value)} className="mt-2 w-full rounded-xl border border-slate-200 px-4 py-3 outline-none focus:border-blue-500" placeholder="you@example.com" /></label>
        <label className="block text-sm font-semibold text-slate-700">Password<input type="password" minLength={8} required value={password} onChange={e => setPassword(e.target.value)} className="mt-2 w-full rounded-xl border border-slate-200 px-4 py-3 outline-none focus:border-blue-500" /></label>
        <button disabled={busy} className="flex w-full items-center justify-center gap-2 rounded-xl bg-blue-600 p-3.5 font-semibold text-white hover:bg-blue-700 disabled:opacity-50">{busy && <LoaderCircle size={18} className="animate-spin"/>}{authMode === "login" ? "Sign in" : "Register"}</button>
      </form>
      <p className="mt-6 text-center text-sm text-slate-500">{authMode === "login" ? "New to CloudVault?" : "Already registered?"} <button className="font-semibold text-blue-600" onClick={() => { setAuthMode(authMode === "login" ? "register" : "login"); setError(""); setNotice(""); }}>{authMode === "login" ? "Create an account" : "Sign in"}</button></p>
      <p className="mt-8 flex items-center justify-center gap-2 text-xs text-slate-400"><ShieldCheck size={15}/> Local development environment</p>
    </div>
  </div>;

  const sidebarButtons: { id: View; label: string; icon: typeof FolderOpen }[] = [
    { id: "drive", label: "My Drive", icon: FolderOpen },
    { id: "recent", label: "Recent files", icon: Clock3 },
    { id: "received", label: "Shared with me", icon: Users },
    { id: "shared", label: "My shared files", icon: Share2 },
  ];
  const title = view === "drive" ? (crumbs.at(-1)?.name || "My Drive") : sidebarButtons.find(b => b.id === view)?.label;
  

  function folderActions(folder: FolderInfo) {
    return <div className="flex shrink-0 items-center gap-1" onClick={e => e.stopPropagation()}>
      <button title="Rename folder" aria-label={`Rename ${folder.name}`} className="rounded-lg p-2 text-slate-500 hover:bg-slate-100" onClick={() => openModal({kind:"rename",folder})}><Pencil size={16}/></button>
      <button title="Move folder" aria-label={`Move ${folder.name}`} className="rounded-lg p-2 text-slate-500 hover:bg-slate-100" onClick={() => openModal({kind:"move-folder",folder})}><MoveRight size={16}/></button>
      <button title="Delete empty folder" aria-label={`Delete ${folder.name}`} className="rounded-lg p-2 text-red-500 hover:bg-red-50" onClick={() => void removeFolder(folder)}><Trash2 size={16}/></button>
    </div>;
  }
  function fileActions(file: CloudFile) {
    return <div className="flex shrink-0 items-center gap-1">
      <button title="Download" aria-label={`Download ${file.filename}`} className="rounded-lg p-2 text-slate-600 hover:bg-slate-100" onClick={() => void download(`/files/${file.id}/download`, file.filename)}><Download size={17}/></button>
      <button title="Share" aria-label={`Share ${file.filename}`} className="rounded-lg p-2 text-blue-600 hover:bg-blue-50" onClick={() => openModal({kind:"share",file})}><Share2 size={17}/></button>
      <button title="Move" aria-label={`Move ${file.filename}`} className="rounded-lg p-2 text-slate-600 hover:bg-slate-100" onClick={() => openModal({kind:"move-file",file})}><MoveRight size={17}/></button>
      <button title="Delete" aria-label={`Delete ${file.filename}`} className="rounded-lg p-2 text-red-500 hover:bg-red-50" onClick={() => void removeFile(file)}><Trash2 size={17}/></button>
    </div>;
  }

  return <div className="min-h-screen bg-slate-50 text-slate-800">
    <div className="flex min-h-screen">
      {sidebarOpen && <button aria-label="Close sidebar" className="fixed inset-0 z-20 bg-slate-950/50 lg:hidden" onClick={() => setSidebarOpen(false)} />}
      <aside className={`${sidebarOpen ? "translate-x-0" : "-translate-x-full"} fixed inset-y-0 left-0 z-30 flex w-64 flex-col border-r border-slate-200 bg-white p-5 transition-transform lg:sticky lg:top-0 lg:h-screen lg:translate-x-0`}>
        <div className="mb-9 flex items-center gap-3"><span className="rounded-xl bg-blue-600 p-2.5 text-white"><Cloud size={25}/></span><span className="text-xl font-bold">CloudVault</span></div>
        <button className="mb-6 flex items-center justify-center gap-2 rounded-xl bg-blue-600 p-3 font-semibold text-white hover:bg-blue-700" onClick={() => inputFile.current?.click()} disabled={uploading}><Upload size={18}/>{uploading ? "Uploading..." : "Upload files"}</button>
        <nav className="space-y-1">
          {sidebarButtons.map(item => <button key={item.id} onClick={() => navigateView(item.id)} className={`flex w-full items-center gap-3 rounded-xl px-3 py-3 text-left text-sm font-medium ${view === item.id ? "bg-blue-50 text-blue-700" : "text-slate-600 hover:bg-slate-50"}`}><item.icon size={20}/>{item.label}</button>)}
        </nav>
        <div className="mt-7 border-t border-slate-100 pt-5"><p className="mb-3 text-xs font-bold uppercase tracking-wider text-slate-400">Folders</p>
          <button onClick={() => navigateFolder(null)} className="mb-1 flex w-full items-center gap-2 rounded-lg p-2 text-left text-sm text-slate-600 hover:bg-slate-50"><Folder size={17}/>Root</button>
          {flatFolders.slice(0, 25).map(folder => <button key={folder.id} onClick={() => navigateFolder(folder.id)} className="flex w-full items-center gap-2 rounded-lg p-2 text-left text-sm text-slate-600 hover:bg-slate-50"><Folder size={17} className="shrink-0 text-amber-500"/><span className="truncate">{folder.name}</span></button>)}
        </div>
        <div className="mt-auto border-t border-slate-100 pt-4"><p className="truncate text-xs text-slate-500">{session.email}</p><button className="mt-2 flex items-center gap-2 text-sm font-semibold text-slate-600 hover:text-red-600" onClick={() => { setSession(null); setFiles([]); setTree([]); setContents(null); setStats(null); setNotice(""); setError(""); }}><LogOut size={17}/>Sign out</button></div>
      </aside>

      <div className="min-w-0 flex-1">
        <header className="sticky top-0 z-10 flex items-center gap-3 border-b border-slate-200 bg-white/95 px-4 py-4 backdrop-blur sm:px-8">
          <button className="rounded-lg p-2 lg:hidden" aria-label="Open sidebar" onClick={() => setSidebarOpen(true)}><Menu size={22}/></button>
          <label className="flex flex-1 items-center gap-3 rounded-xl bg-slate-100 px-4 py-2.5 text-slate-500"><Search size={19}/><input value={search} onChange={e => setSearch(e.target.value)} placeholder="Search all files and folders" className="min-w-0 flex-1 bg-transparent text-sm text-slate-800 outline-none" /></label>
          <button title="Refresh data" className="rounded-lg p-2 text-slate-500 hover:bg-slate-100" onClick={() => void refreshData(session.token).then(() => { if (view === "drive") return loadContents(session.token, currentFolder); }).catch(err => setError(readableError(err)))}><RefreshCw size={20}/></button>
          <span className="hidden rounded-full bg-blue-100 px-3 py-2 text-xs font-semibold text-blue-700 sm:block">{session.email.split("@")[0]}</span>
        </header>

        <main className="mx-auto max-w-7xl p-4 sm:p-8">
          <div className="mb-6 flex flex-wrap items-start justify-between gap-4"><div><p className="text-sm font-medium text-blue-600">Cloud storage dashboard</p><h1 className="mt-1 text-3xl font-bold tracking-tight text-slate-900">{search.trim() ? "Search results" : title}</h1>
            {view === "recent" && !search && <p className="mt-1 text-xs text-slate-500">Most recently added by file ID; actual upload dates are not stored yet.</p>}
          </div>
          <div className="flex items-center gap-2">
            {view === "drive" && !search && <button className="flex items-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-sm font-semibold hover:bg-slate-100" onClick={() => openModal({kind:"create"})}><FolderPlus size={18}/>New folder</button>}
            <button disabled={uploading} onClick={() => inputFile.current?.click()} className="flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-blue-700 disabled:opacity-50"><Upload size={18}/>{uploading ? "Uploading..." : "Upload"}</button>
          </div></div>
          {view === "drive" && !search && <div className="mb-6 flex flex-wrap items-center gap-2 text-sm text-slate-500"><button className="hover:text-blue-600" onClick={() => navigateFolder(null)}>My Drive</button>{crumbs.map(folder => <span key={folder.id} className="flex items-center gap-2"><ChevronRight size={15}/><button onClick={() => navigateFolder(folder.id)} className="hover:text-blue-600">{folder.name}</button></span>)}</div>}
          {error && <div role="alert" className="mb-5 flex justify-between gap-3 rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-700">{error}<button aria-label="Dismiss error" onClick={() => setError("")}><X size={17}/></button></div>}
          {notice && <div role="status" className="mb-5 flex justify-between gap-3 rounded-xl border border-green-200 bg-green-50 p-4 text-sm text-green-700">{notice}<button aria-label="Dismiss notification" onClick={() => setNotice("")}><X size={17}/></button></div>}

          <section className="mb-7 grid gap-4 sm:grid-cols-3">
            <div className="rounded-2xl border border-slate-200 bg-white p-5"><HardDrive className="mb-3 text-blue-600"/><p className="text-xs text-slate-500">Your files</p><p className="mt-1 text-2xl font-bold">{stats?.total_files ?? files.length}</p></div>
            <div className="rounded-2xl border border-slate-200 bg-white p-5"><Cloud className="mb-3 text-blue-600"/><p className="text-xs text-slate-500">Files in AWS S3</p><p className="mt-1 text-2xl font-bold">{stats?.s3_files ?? files.filter(f => f.storage === "s3").length}</p></div>
            <div className="rounded-2xl border border-slate-200 bg-white p-5"><Database className="mb-3 text-blue-600"/><p className="text-xs text-slate-500">Measured storage</p><p className="mt-1 text-2xl font-bold">{stats ? bytesLabel(stats.total_measured_bytes) : "—"}</p><p className="mt-1 text-xs text-slate-400">{stats ? `${stats.measured_files} measured; ${stats.unknown_size_files} unmeasured` : "Storage report unavailable"} • Not a quota</p></div>
          </section>

          {(view === "drive" || view === "recent" || search.trim()) ? <section className="relative rounded-2xl border border-slate-200 bg-white p-5 shadow-sm sm:p-6" onDragOver={e => { e.preventDefault(); setDragging(true); }} onDragLeave={e => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setDragging(false); }} onDrop={(e: DragEvent<HTMLElement>) => { e.preventDefault(); setDragging(false); void uploadFiles(Array.from(e.dataTransfer.files)); }}>
            {dragging && <div className="pointer-events-none absolute inset-0 z-10 flex items-center justify-center rounded-2xl border-2 border-dashed border-blue-600 bg-blue-50/95 text-lg font-bold text-blue-700">Drop to upload {view === "drive" && currentFolder !== null ? "into this folder" : "into My Drive"}</div>}
            <div className="mb-5 flex flex-wrap items-center justify-between gap-3"><h2 className="text-lg font-bold text-slate-900">{search ? "Matching items" : view === "recent" ? "Latest files" : "Folder contents"}</h2><div className="flex rounded-lg border border-slate-200 p-1"><button aria-label="Grid view" onClick={() => setLayout("grid")} className={`rounded-md p-2 ${layout === "grid" ? "bg-blue-100 text-blue-700" : "text-slate-500"}`}><LayoutGrid size={18}/></button><button aria-label="List view" onClick={() => setLayout("list")} className={`rounded-md p-2 ${layout === "list" ? "bg-blue-100 text-blue-700" : "text-slate-500"}`}><List size={18}/></button></div></div>
            {loading && view === "drive" && <p className="mb-3 flex items-center gap-2 text-sm text-slate-500"><LoaderCircle className="animate-spin" size={17}/>Loading folder contents...</p>}
            {filteredFolders.length === 0 && filteredFiles.length === 0 && <div className="py-16 text-center text-slate-400"><FolderOpen size={42} className="mx-auto mb-3"/><p className="font-medium">No items to display</p><p className="mt-1 text-sm">Create a folder or upload a file to begin.</p></div>}
            <div className={layout === "grid" ? "grid gap-3 sm:grid-cols-2 xl:grid-cols-3" : "space-y-2"}>
              {filteredFolders.map(folder => <div key={`folder-${folder.id}`} className="flex min-w-0 items-center justify-between gap-2 rounded-xl border border-slate-200 p-3 hover:border-blue-300 hover:bg-blue-50/40"><button className="flex min-w-0 flex-1 items-center gap-3 text-left" onClick={() => navigateFolder(folder.id)}><Folder size={27} className="shrink-0 text-amber-500"/><span className="truncate text-sm font-semibold" title={folder.name}>{folder.name}</span></button>{folderActions(folder)}</div>)}
              {filteredFiles.map(file => <div key={`file-${file.id}`} className="flex min-w-0 items-center justify-between gap-2 rounded-xl border border-slate-200 p-3 hover:border-blue-300"><div className="flex min-w-0 flex-1 items-center gap-3"><span className="shrink-0 text-blue-600">{fileIcon(file.filename)}</span><div className="min-w-0"><p className="truncate text-sm font-semibold" title={file.filename}>{file.filename}</p><p className="text-xs text-slate-400">{file.storage === "s3" ? "Amazon S3" : "Local / legacy"} • #{file.id}</p></div></div>{fileActions(file)}</div>)}
            </div>
            <p className="mt-5 text-xs text-slate-400">Drag files here to upload. Maximum 10 MB per file.</p>
          </section> : null}

          {!search && view === "received" && <section className="rounded-2xl border border-slate-200 bg-white p-5"><h2 className="mb-4 text-lg font-bold">Files shared with you</h2>{received.length === 0 && <p className="text-sm text-slate-500">No files have been shared with this account.</p>}{received.map(item => <div key={item.id} className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 py-4"><div><p className="font-semibold">{item.filename || `File #${item.file_id}`}</p><p className="text-xs text-slate-500">Share #{item.id} • {item.active ? "Active" : "Unavailable"} • {item.download_count}/{item.max_downloads} downloads used</p></div><button disabled={!item.active} onClick={() => void download(`/shares/received/${item.id}/download`, item.filename || "shared-file")} className="flex items-center gap-2 rounded-lg bg-blue-600 px-3 py-2 text-sm text-white disabled:opacity-50"><Download size={16}/>Download</button></div>)}</section>}
          {!search && view === "shared" && <section className="rounded-2xl border border-slate-200 bg-white p-5"><h2 className="mb-4 text-lg font-bold">Sharing permissions you created</h2>{shared.length === 0 && <p className="text-sm text-slate-500">You haven't shared any files yet.</p>}{shared.map(item => <div key={item.id} className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 py-4"><div><p className="font-semibold">{item.filename || `File #${item.file_id}`}</p><p className="text-xs text-slate-500">{item.type === "link" ? "Secret link" : `Recipient: ${item.recipient_email}`} • {item.active ? "Active" : "Inactive"} • {item.download_count}/{item.max_downloads} used</p></div><button disabled={item.revoked} onClick={() => void revokeShare(item)} className="rounded-lg border border-red-200 px-3 py-2 text-sm text-red-600 disabled:opacity-50">Revoke</button></div>)}<p className="mt-4 text-xs text-slate-400">A link's secret token is shown once at creation and cannot be reconstructed from the database.</p></section>}
        </main>
      </div>
    </div>
    <input type="file" ref={inputFile} multiple className="hidden" accept=".pdf,.png,.jpg,.jpeg,.txt,.docx,.xlsx,.pptx,.zip" onChange={e => { void uploadFiles(Array.from(e.target.files || [])); e.target.value = ""; }}/>

    {modal && <div className="fixed inset-0 z-40 flex items-center justify-center bg-slate-950/60 p-4" onMouseDown={e => { if (e.target === e.currentTarget) setModal(null); }}>
      <div role="dialog" aria-modal="true" className="w-full max-w-lg rounded-2xl bg-white p-6 shadow-2xl">
        <div className="mb-5 flex items-center justify-between"><h2 className="text-xl font-bold text-slate-900">{{create:"Create folder",rename:"Rename folder","move-file":"Move file","move-folder":"Move folder",share:"Share file"}[modal.kind]}</h2><button aria-label="Close dialog" onClick={() => setModal(null)} className="rounded-lg p-2 text-slate-500 hover:bg-slate-100"><X size={20}/></button></div>
        {error && <p className="mb-4 rounded-lg bg-red-50 p-3 text-sm text-red-700">{error}</p>}
        {modal.kind === "share" && newShareLink ? <div className="space-y-4"><p className="text-sm text-slate-600">Your new share link is ready. Copy it now—CloudVault cannot display this secret link again.</p><input readOnly value={newShareLink} onFocus={e => e.target.select()} className="w-full rounded-xl border border-slate-200 p-3 text-sm"/><button onClick={() => void copyLink()} className="flex items-center gap-2 rounded-xl bg-blue-600 px-4 py-3 text-white"><Copy size={17}/>Copy link</button><p className="text-xs text-amber-700">This localhost link works only on your computer until you deploy CloudVault with HTTPS.</p></div> : <form onSubmit={submitModal} className="space-y-4">
          {(modal.kind === "create" || modal.kind === "rename") && <label className="block text-sm font-semibold">Folder name<input required maxLength={100} value={nameInput} onChange={e => setNameInput(e.target.value)} className="mt-2 w-full rounded-xl border border-slate-200 p-3 outline-none focus:border-blue-500"/></label>}
          {(modal.kind === "move-file" || modal.kind === "move-folder") && <label className="block text-sm font-semibold">Move to<select value={destination} onChange={e => setDestination(e.target.value)} className="mt-2 w-full rounded-xl border border-slate-200 p-3"><option value="root">My Drive (root)</option>{flatFolders.filter(f => modal.kind !== "move-folder" || f.id !== modal.folder?.id).map(folder => <option key={folder.id} value={folder.id}>{folder.name} (#{folder.id})</option>)}</select><span className="mt-2 block text-xs font-normal text-slate-500">Moving a folder into its descendant is blocked by the backend.</span></label>}
          {modal.kind === "share" && <>
            <p className="truncate text-sm text-slate-500">{modal.file?.filename}</p>
            <div className="flex rounded-xl bg-slate-100 p-1"><button type="button" onClick={() => setShareMode("link")} className={`flex-1 rounded-lg p-2 text-sm font-semibold ${shareMode === "link" ? "bg-white text-blue-700 shadow-sm" : "text-slate-500"}`}>Secret link</button><button type="button" onClick={() => setShareMode("user")} className={`flex-1 rounded-lg p-2 text-sm font-semibold ${shareMode === "user" ? "bg-white text-blue-700 shadow-sm" : "text-slate-500"}`}>Registered user</button></div>
            {shareMode === "link" ? <label className="block text-sm font-semibold">Optional password<input type="password" minLength={8} value={sharePassword} onChange={e => setSharePassword(e.target.value)} placeholder="Leave blank for no password" className="mt-2 w-full rounded-xl border border-slate-200 p-3" /></label> : <label className="block text-sm font-semibold">Recipient email<input type="email" required value={recipient} onChange={e => setRecipient(e.target.value)} className="mt-2 w-full rounded-xl border border-slate-200 p-3" placeholder="recipient@example.com"/></label>}
            <div className="grid grid-cols-2 gap-3"><label className="block text-sm font-semibold">Expires after (hours)<input type="number" min={1} max={720} required value={expiryHours} onChange={e => setExpiryHours(Number(e.target.value))} className="mt-2 w-full rounded-xl border border-slate-200 p-3" /></label><label className="block text-sm font-semibold">Download limit<input type="number" min={1} max={1000} required value={maxDownloads} onChange={e => setMaxDownloads(Number(e.target.value))} className="mt-2 w-full rounded-xl border border-slate-200 p-3" /></label></div>
          </>}
          <button disabled={busy} className="flex w-full items-center justify-center gap-2 rounded-xl bg-blue-600 p-3 font-semibold text-white hover:bg-blue-700 disabled:opacity-50">{busy && <LoaderCircle className="animate-spin" size={18}/>}{{create:"Create folder",rename:"Save name","move-file":"Move file","move-folder":"Move folder",share:"Create share"}[modal.kind]}</button>
        </form>}
      </div>
    </div>}
  </div>;
}
