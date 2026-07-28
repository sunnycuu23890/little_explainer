(function(){
function init(){
var root=document.getElementById('body-__SLUG__');if(!root||root.dataset.opInit)return;root.dataset.opInit='1';
var segs=root.querySelectorAll('.op-seg');if(!segs.length)return;
var views={article:root.querySelector('#op-article'),board:root.querySelector('#op-board'),comic:root.querySelector('#op-comic')};
var cur='article',busy=false;
function show(k,animate){
  if(k===cur||busy)return;
  if(!views[k]){var w=document.querySelector('.wall-fade')||document.querySelector('.wall');if(w)w.scrollIntoView({behavior:'smooth',block:'center'});return;}
  if(!views[k])return;
  segs.forEach(function(t){t.classList.toggle('is-on',t.dataset.v===k);});
  var oldV=views[cur],newV=views[k];cur=k;
  try{history.replaceState(null,'',k==='article'?location.pathname+location.search:'#'+k);}catch(e){}
  function reveal(){oldV.hidden=true;oldV.classList.remove('op-out');newV.hidden=false;
    if(animate){newV.classList.add('op-in');setTimeout(function(){newV.classList.remove('op-in');},350);}
    var y=newV.getBoundingClientRect().top+window.pageYOffset-70;
    if(window.pageYOffset>y)window.scrollTo({top:y,behavior:'smooth'});busy=false;}
  if(animate){busy=true;oldV.classList.add('op-out');setTimeout(reveal,150);}else{reveal();}
}
segs.forEach(function(t){t.addEventListener('click',function(){show(t.dataset.v,true);});});
var head=document.querySelector('.site-header'),bar=root.querySelector('.op-switchbar');
function syncTop(){if(!bar)return;var hidden=head&&head.classList.contains('hide')&&window.matchMedia('(max-width:900px)').matches;bar.style.top=((head&&!hidden)?head.offsetHeight:0)+'px';}
if(head&&bar){syncTop();try{new MutationObserver(syncTop).observe(head,{attributes:true,attributeFilter:['class']});}catch(e){}window.addEventListener('resize',syncTop);}
if(location.hash==='#board')show('board',false);else if(location.hash==='#comic')show('comic',false);
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init);else init();
})();