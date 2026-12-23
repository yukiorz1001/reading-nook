"""阅读页的批注条和划线。

nook.py 启动时 import 它，app.py 不动。改的都是 app.READER_HTML：
- 「划线 / 写想法」原本弹在选区下面，和 iOS 自带的「拷贝 / 查询」菜单叠在一起，
  点到的是系统菜单。现在固定在底部翻页栏上面，居中。
- 按钮 touchstart 阻止默认、touchend 触发，一碰选区不会先没了。
- 选区跨了两段时只取第一段。原版把整段带换行的字存成锚点，可正文是按段找锚点的，
  跨段的锚点哪段都对不上，存了也画不出来，看着就是点了没反应。
- 点划过的字，弹出来的按钮写「取消划线」（带想法的写「删掉这条想法」）。
- mark 里的字色跟正文走。浏览器默认把 mark 里的字涂黑，夜间主题上看不清。
- 同一句只留一条划线：已经划过的再点划线不重复存；取消划线把这句重复的划线一起删。
  原版每点一次存一条，点了没反应多点几下就留下好几条一样的，删一条清单里还剩。
- 从右上角清单点开再删的，删完回到清单，清单和数字当场刷新。
"""
import app

CSS = """
#tool{left:50%!important;top:auto!important;right:auto;
bottom:calc(60px + env(safe-area-inset-bottom));transform:translateX(-50%);
background:rgba(44,44,52,.92);border:.5px solid rgba(255,255,255,.18);border-radius:999px;
padding:6px 8px;gap:4px;box-shadow:0 8px 24px rgba(0,0,0,.35);
backdrop-filter:blur(20px) saturate(180%);-webkit-backdrop-filter:blur(20px) saturate(180%);
-webkit-user-select:none;user-select:none;-webkit-touch-callout:none}
#tool button{color:#fff;font-size:15px;padding:8px 16px;border-radius:999px;white-space:nowrap}
#tool button:active{background:rgba(255,255,255,.14)}
mark{color:inherit}
.del{display:inline-block;margin:2px 0 12px;padding:6px 14px;border-radius:999px;font-size:13px;
color:var(--pink-ink);background:var(--pink);border:1px solid var(--pink-line)}
"""

JS = """<script>
(function(){
 const t=document.getElementById("tool");if(!t)return;
 t.innerHTML=`<button data-a="line">🖊 划线</button><button data-a="note">💭 写想法</button>`;
 t.querySelectorAll("button").forEach(b=>{
  const go=e=>{e.preventDefault();e.stopPropagation();mk(b.dataset.a==="note"?null:"");};
  b.addEventListener("touchstart",e=>e.preventDefault(),{passive:false});
  b.addEventListener("touchend",go,{passive:false});
  b.addEventListener("click",go);
 });
 window.selInfo=function(){
  const s=window.getSelection();
  if(!s||s.isCollapsed)return null;
  const parts=s.toString().split(String.fromCharCode(10)).map(x=>x.trim()).filter(x=>x.length>=2);
  const a=(parts[0]||"").slice(0,300);
  if(!a)return null;
  if(!$("page").contains(s.anchorNode))return null;
  return {text:a,rect:s.getRangeAt(0).getBoundingClientRect(),node:s.anchorNode};
 };
 $("alist").addEventListener("click",e=>{
  const it=e.target.closest(".ai");
  if(it&&!it.classList.contains("toc"))window.__fromList=true;
 },true);
 $("mask").addEventListener("click",()=>{window.__fromList=false;},true);
 const api=ch=>"/api/annotations/"+encodeURIComponent(SLUG)+"/"+ch;
 const redraw=()=>{FLOW?renderScroll():render();};
 window.saveAnno=async function(anchor,note){
  const ch=pendCh,L=loaded.find(x=>x.ch===ch);
  if(!note&&L&&L.annos.some(a=>a.anchor===anchor&&!a.note)){closeAll();return;}
  await fetch(api(ch),{method:"POST",headers:{"Content-Type":"application/json"},
   body:JSON.stringify({anchor:anchor,note:note,who:"user"})});
  await reloadAnnos(ch);closeAll();redraw();
 };
 window.delAnno=async function(id){
  const f=findAnno(id);if(!f)return;
  const ids=f.a.note?[id]:f.L.annos.filter(a=>a.anchor===f.a.anchor&&!a.note).map(a=>a.id);
  for(const x of ids)await fetch(api(f.L.ch)+"?id="+x,{method:"DELETE"});
  await reloadAnnos(f.L.ch);
  const back=window.__fromList;window.__fromList=false;
  closeAll();redraw();
  if(back)$("abtn").onclick();
 };
})();
</script>"""

_STYLE_END = "</style></head>"
_DEL = "删除这条</button>';"
_DEL_NEW = "'+(a.note?'删掉这条想法':'取消划线')+'</button>';"
_END = "</body></html>"

_h = app.READER_HTML
if all(s in _h for s in (_STYLE_END, _DEL, _END)):
    _h = _h.replace(_STYLE_END, CSS + _STYLE_END, 1)
    _h = _h.replace(_DEL, _DEL_NEW, 1)
    _h = _h.replace(_END, JS + _END, 1)
    app.READER_HTML = _h
else:
    print("reader_fix: 阅读页模板对不上，跳过")
