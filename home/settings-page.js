// Settings shares Home’s theme, keycaps and icons.
export const SETTINGS_CSS = `
.hfoot a.hup{text-decoration:none;border-radius:6px}
.settings{display:grid;grid-template-rows:auto minmax(0,1fr);grid-template-columns:244px minmax(0,1fr);height:100dvh;padding-top:env(safe-area-inset-top);background:var(--f-plate);color:var(--f-ink);font:14px/1.45 var(--f-body);overflow-wrap:anywhere}
.settings header,.settings footer,.setting,.settings nav,.settings aside a,.schoice{display:flex;align-items:center;gap:12px}
.settings header{grid-column:1/-1;padding:7px 24px;border-bottom:1px solid var(--f-line);font-size:18px;font-weight:600}
.settings header a{display:grid;place-items:center;width:44px;height:44px;margin-left:-12px;text-decoration:none}
.settings header small,.settings aside small{margin-left:auto}
.settings aside{background:var(--f-rail);padding:20px 14px;overflow:auto}
.settings aside a{padding:8px 12px;border-radius:7px;text-decoration:none}
.settings aside a:hover{background:var(--f-plate)}
.settings aside a[aria-current]{background:var(--f-hi);font-weight:600}
.settings aside hr{border:none;border-top:1px solid var(--f-off);margin:22px 10px}
.settings main{display:block;min-width:0;overflow:auto;padding:0}
.settings article{width:min(100%,816px);padding:34px 48px 80px;margin:auto}
.settings form,.settings fieldset{display:block;min-width:0;border:none;margin:0;padding:0}
.settings h1{margin:0;font-size:24px;letter-spacing:-.6px}
.settings h2{font-size:16px;margin:28px 0 4px}
.settings h3{font-size:11px;color:var(--f-mute);text-transform:uppercase;letter-spacing:1px;margin:12px 12px 7px}
.settings small,.settings p{color:var(--f-mute);font-size:13px;font-weight:400}
.settings p{margin:6px 0 10px;white-space:pre-wrap}
.settings strong{color:var(--f-runt)}
.setting{border-bottom:1px solid var(--f-line);padding:14px 0;justify-content:space-between}
.sbtns{display:flex;flex:none;gap:8px}
.settings .push button:disabled{opacity:.45}
.setting small,.schoice small{display:block;margin-top:3px}
.settings :is(select,input,textarea){width:222px;max-width:100%;height:auto;flex:none;font:inherit;color:inherit;background:var(--f-hi);border:1px solid var(--f-off);border-radius:6px;padding:8px 12px}
.settings textarea{font:13px/1.5 monospace;resize:vertical}
.settings :focus-visible{outline:2px solid var(--f-focus);outline-offset:1px}
.settings .hb{min-height:36px;max-width:100%;white-space:normal;border-radius:6px}
.settings footer{justify-content:flex-end;margin-top:26px;flex-wrap:wrap}
.settings nav{gap:0 24px;border-bottom:1px solid var(--f-line);color:var(--f-mute);flex-wrap:wrap}
.settings nav a{padding:10px 0;text-decoration:none}
.settings nav a:hover,.settings header a:hover{text-decoration:underline}
.settings nav a[aria-current]{color:var(--f-ink);border-bottom:2px solid;font-weight:600}
.snote{padding:14px 16px;border-radius:8px;background:var(--f-tone);margin:20px 0;font-size:13px}
.settings [role=alert]{color:var(--f-red)}
.settings details{padding:15px 0;border-bottom:1px solid var(--f-line)}
.settings summary{cursor:pointer;font-weight:500;padding:4px}
.settings :is(details,.setting)+button{margin-top:12px}
.schoice{align-items:flex-start;gap:10px;margin:14px 0;cursor:pointer}
.settings .schoice input{width:18px;height:18px;margin:1px 0;accent-color:var(--f-ink)}
.settings header select{display:none}
.settings .i{width:20px;height:20px;flex:none}
.inow{display:flex;align-items:center;gap:10px;min-width:0;max-width:100%}
.inow b{min-width:0;overflow-wrap:anywhere}
.settings .inow .hb{flex:none;white-space:nowrap}
.ipick{padding:14px 0}
.settings .ipick input[type=search]{width:100%;box-sizing:border-box}
.igrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(44px,1fr));max-height:276px;overflow:auto}
.igrid label{position:relative;display:grid;place-items:center;height:44px;border-radius:7px;cursor:pointer}
.igrid label:is(:hover,:has(:checked)){background:var(--f-hi)}
.igrid label:has(:checked){outline:2px solid var(--f-ink);outline-offset:-2px}
.igrid label:has(:focus-visible){outline:2px solid var(--f-focus);outline-offset:-2px}
.settings .igrid input{position:absolute;inset:0;width:100%;height:100%;margin:0;opacity:0;cursor:pointer}
@media(max-width:760px){
.settings{grid-template-columns:minmax(0,1fr)}
.settings aside,.settings header small{display:none}
.settings header{padding:6px 16px;gap:6px}
.settings header select{display:block;min-width:0;width:auto;flex:0 1 auto;margin-left:auto}
.settings article{padding:20px 16px 72px}
.setting{align-items:start;flex-direction:column;gap:8px}
.settings :is(input,select,textarea){width:100%;font-size:16px}
.settings :is(input:not([type=radio],[type=checkbox]),select,.hb,summary,nav a,.schoice){min-height:44px}
.settings nav{gap:0 15px}
.settings summary{padding:12px 0}
}
`;
