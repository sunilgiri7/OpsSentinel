import {useEffect, useRef} from "react";
import type {ReactNode} from "react";

const paths: Record<string,string> = {
  sites:"M3 21h18M5 21V6l9-3v18M14 10h5v11M8 8v1m3-2v1M8 12v1m3-2v1m-3 3v1m3-2v1",
  vendors:"M3 10l2-6h14l2 6M4 11v9h16v-9M3 10c0 3 4 3 4 0 0 3 5 3 5 0 0 3 5 3 5 0 0 3 4 3 4 0M9 20v-5h5v5",
  assets:"M12 2l9 5v10l-9 5-9-5V7zM3 7l9 5 9-5m-9 5v10m-5-17 9 5",
  contacts:"M4 3h15v18H4zM2 7h4m-4 5h4m-4 5h4m4-9a2 2 0 104 0 2 2 0 10-4 0m-2 9c0-5 8-5 8 0",
  settings:"M4 6h9m4 0h3M4 12h3m4 0h9M4 18h9m4 0h3M13 4v4m-6 2v4m6 2v4",
  team:"M9 12a4 4 0 100-8 4 4 0 100 8m-7 8c0-8 14-8 14 0m0-15c5-1 6 6 1 7m1 3c3 0 4 2 4 5",
  plus:"M12 5v14M5 12h14", search:"M17 17l4 4m-3-11a7 7 0 11-14 0 7 7 0 0114 0",
  arrow:"M4 12h15m-6-6 6 6-6 6", down:"m7 10 5 5 5-5", close:"m6 6 12 12M18 6 6 18",
  exit:"M9 4H4v16h5m-1-8h13m-5-5 5 5-5 5", workspace:"M3 3h8v8H3zm11 0h7v8h-7zM3 14h8v7H3zm11 0h7v7h-7z",
  upload:"M12 16V3m-5 5 5-5 5 5M4 15v5h16v-5", download:"M12 3v13m-5-5 5 5 5-5M4 18v3h16v-3",
  lock:"M5 10h14v11H5zm3 0V7a4 4 0 018 0v3m-4 4v3", globe:"M12 2a10 10 0 100 20 10 10 0 000-20m0 0c-6 5-6 15 0 20 6-5 6-15 0-20M3 9h18M3 15h18",
  wallet:"M3 6h17v14H3zm0 0 13-4v4m0 6h5v4h-5z", folder:"M2 6h8l2 3h10l-2 11H3z",
  edit:"m5 16 10-11 4 4L8 20l-4 1zM14 6l4 4",
};
export function Icon({name,size=18}:{name:string;size?:number}){
  return <svg aria-hidden="true" width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.65" strokeLinecap="round" strokeLinejoin="round"><path d={paths[name]}/></svg>;
}
export function Brand(){
  return <div className="brand"><span className="sigil" aria-hidden="true"><i/><i/><i/></span>OpsSentinel</div>;
}
export function Dialog({title,close,children}:{title:string;close:()=>void;children:ReactNode}){
  const ref=useRef<HTMLDialogElement>(null);
  useEffect(()=>{const dialog=ref.current; dialog?.showModal();return ()=>dialog?.close();},[]);
  return <dialog ref={ref} onCancel={e=>{e.preventDefault();close();}} aria-label={title}>
    <div className="dialog-bar"><span>Registry</span><button type="button" className="icon-only" aria-label="Close editor" onClick={close}><Icon name="close"/></button></div>
    {children}
  </dialog>;
}
