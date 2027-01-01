/* ShopDress cart: kept in this browser only. Help: /help/faq.html */
(function(){
  var KEY='sd_cart';
  function load(){try{return JSON.parse(localStorage.getItem(KEY))||[]}catch(e){return []}}
  function save(c){try{localStorage.setItem(KEY,JSON.stringify(c))}catch(e){} count()}
  function count(){var n=load().reduce(function(a,i){return a+i.qty},0);var el=document.getElementById('cart-count');if(el)el.textContent=n}
  function toast(t){var d=document.createElement('div');d.className='toast';d.textContent=t;document.body.appendChild(d);setTimeout(function(){d.remove()},2200)}
  document.addEventListener('click',function(ev){
    var b=ev.target.closest('[data-add]');if(!b)return;
    var cs=document.querySelector('[data-colors]'),cv=document.getElementById('color');
    if(cs&&cv&&!cv.value){cs.scrollIntoView({behavior:'smooth',block:'center'});toast('Pick a color first');return}
    var p=JSON.parse(b.getAttribute('data-add'));
    p.size=(document.getElementById('size')||{}).value||'';p.color=((document.getElementById('color')||{}).value||'').trim()||'As pictured';
    /* real CJ colors/sizes (product pages with a color picker): the exact variant, its price and photo */
    var vb=document.getElementById('buy');
    if(vb&&vb.getAttribute('data-vid')){p.vid=vb.getAttribute('data-vid');p.color=vb.getAttribute('data-color')||p.color;p.size=vb.getAttribute('data-size')||p.size;p.price=+vb.getAttribute('data-price')||p.price;if(vb.getAttribute('data-img'))p.image=vb.getAttribute('data-img')}
    else if(document.getElementById('sd-variants')){toast('That color and size is sold out. Pick another.');return}
    var c=load(),hit=c.find(function(i){return i.id===p.id&&(p.vid?i.vid===p.vid:(!i.vid&&i.size===p.size&&i.color===p.color))});
    if(hit)hit.qty++;else{p.qty=1;c.push(p)}save(c);toast('Added to cart ✓');
  });
  function money(n){return '$'+n.toFixed(2)}
  function esc(t){return String(t==null?'':t).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
  /* Expected arrival: ships in 1-3 business days, arrives in 5-10 (the promise on /help/shipping.html) */
  function eta(){function add(n){var d=new Date();while(n>0){d.setDate(d.getDate()+1);if(d.getDay()%6)n--}return d}
    try{var f=new Intl.DateTimeFormat('en-US',{weekday:'short',month:'short',day:'numeric'});return f.format(add(5))+' to '+f.format(add(10))}catch(e){return 'in 5 to 10 business days'}}
  /* Cart page: items with -/+ and Remove on the left; order summary (subtotal, shipping, total, free-shipping meter,
     discount code, Checkout and PayPal) in a sticky card on the right, on top of the items on phones. */
  function renderCart(){
    var box=document.getElementById('cart');if(!box)return;var c=load(),side=document.getElementById('cart-summary');
    if(!c.length){if(side)side.hidden=true;box.innerHTML='<p>Your cart is empty. Find something you love:</p><p class="also"><a href="women/">Women</a> · <a href="men/">Men</a> · <a href="kids/">Kids</a> · <a href="shoes/">Shoes</a> · <a href="accessories/">Accessories</a> · <a href="clearance/">Clearance</a> · <a href="search/">Search</a></p>';paypal();return}
    var sub=c.reduce(function(a,i){return a+i.price*i.qty},0),n=c.reduce(function(a,i){return a+i.qty},0);
    var free=sub>=window.SD_FREE,ship=free?0:(+window.SD_SHIP||0),total=sub+ship;
    box.innerHTML='<p class="eta-chip">Usually arrives '+eta()+'</p>'+c.map(function(i,k){return '<div class="cart-row"><img src="'+esc(i.image)+'" alt="'+esc(i.name)+'"" loading="lazy"><div><b>'+esc(i.name)+'</b><div class="hint">Size: '+esc(i.size)+' · Color: '+esc(i.color)+'</div>'+
      '<span class="stepper"><button type="button" data-step="-1" data-k="'+k+'" aria-label="One fewer '+esc(i.name)+'">&minus;</button><span aria-live="polite">'+i.qty+'</span><button type="button" data-step="1" data-k="'+k+'" aria-label="One more '+esc(i.name)+'"'+(i.qty>=20?' disabled':'')+'>+</button></span>'+
      '<button class="rm" data-rm="'+k+'" aria-label="Remove '+esc(i.name)+'">Remove</button></div><b>'+money(i.price*i.qty)+'</b></div>'}).join('')+
      '<p class="hint">Wrong size or color? Remove it and add it again from the product page. <a href="help/size-guide.html">Size guide</a></p>';
    if(side){
      side.hidden=false;
      document.getElementById('sum-rows').innerHTML='<dt>Subtotal ('+n+' item'+(n>1?'s':'')+')</dt><dd>'+money(sub)+'</dd><dt>Shipping</dt><dd>'+(ship?money(ship):'<span class="free">Free</span>')+'</dd>'+
        '<dt>Sales tax</dt><dd>'+(window.SD_TAX?'Worked out at payment':'None added')+'</dd><dt class="grand">Total</dt><dd class="grand">'+money(total)+'</dd>';
      var pct=Math.min(100,Math.round(sub/window.SD_FREE*100));
      document.getElementById('ship-fill').style.width=pct+'%';
      document.getElementById('ship-meter').className='ship-meter'+(free?' done':'');
      document.getElementById('ship-msg').textContent=free?'You get free shipping.':'Add '+money(window.SD_FREE-sub)+' more for free shipping.';
      var btn=document.getElementById('checkout');if(btn&&!btn.disabled)btn.textContent='Checkout securely · '+money(total);
    }
    paypal();
  }
  /* -/+ buttons in the cart (1 to 20 each; - at 1 removes the item) */
  document.addEventListener('click',function(ev){var b=ev.target.closest('[data-step]');if(!b)return;var c=load(),i=c[+b.getAttribute('data-k')];if(!i)return;
    i.qty+= +b.getAttribute('data-step');if(i.qty<1)c.splice(+b.getAttribute('data-k'),1);else i.qty=Math.min(20,i.qty);save(c);renderCart()});
  function cartItems(){return load().map(function(i){return {id:i.id,vid:i.vid||'',qty:i.qty,size:i.size,color:i.color}})}
  function code(){return ((document.getElementById('sd-code')||{}).value||'').trim()}
  /* PayPal button under "Checkout securely". Shown only when PayPal is set up (/api/paypal-config).
     Prices are worked out on the server (functions/api/paypal-order.js), never here. Help: README.md > "PayPal" */
  var pp={state:''};
  function paypal(){
    var box=document.getElementById('paypal-box');if(!box)return;
    box.hidden=!load().length||!pp.ok;if(pp.state)return;pp.state='loading';
    fetch('/api/paypal-config').then(function(r){return r.json()}).then(function(cfg){
      if(!cfg.clientId){pp.state='off';return}
      var s=document.createElement('script');
      s.src='https://www.paypal.com/sdk/js?client-id='+encodeURIComponent(cfg.clientId)+'&currency=USD&intent=capture&components=buttons&disable-funding=card,credit';
      s.onload=function(){
        pp.ok=true;box.hidden=!load().length;
        var msg=function(t){var m=document.getElementById('pp-msg');if(m)m.textContent=t};
        window.paypal.Buttons({
          style:{color:'blue',shape:'pill',label:'paypal',height:44},
          createOrder:function(){msg('');return fetch('/api/paypal-order',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({items:cartItems(),code:code()})})
            .then(function(r){return r.json()}).then(function(d){if(!d.id){msg(d.error||'PayPal is busy. Please try again.');throw new Error(d.error)}return d.id})},
          onApprove:function(data,actions){msg('Finishing your PayPal payment…');return fetch('/api/paypal-capture',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({orderID:data.orderID})})
            .then(function(r){return r.json()}).then(function(d){if(d.ok){location.href=d.url;return}if(d.retry)return actions.restart();msg(d.error||'PayPal couldn\'t take the payment. You have not been charged.')})},
          onError:function(){msg('PayPal had a problem. You have not been charged. Please try again or use Checkout securely.')}
        }).render('#paypal-buttons');
      };
      s.onerror=function(){pp.state='off'};
      document.head.appendChild(s);
    }).catch(function(){pp.state=''});
  }
  document.addEventListener('click',function(ev){
    var r=ev.target.closest('[data-rm]');if(r){var c=load();c.splice(+r.getAttribute('data-rm'),1);save(c);renderCart();return}
    if(ev.target.id==='checkout'){
      var items=cartItems();
      if(window.SD_CHECKOUT){
        ev.target.disabled=true;ev.target.textContent='Opening secure checkout…';
        fetch(window.SD_CHECKOUT,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({items:items,code:code()})})
          .then(function(r){return r.json()}).then(function(d){if(d.url)location.href=d.url;else throw d})
          .catch(function(d){ev.target.disabled=false;ev.target.textContent='Checkout securely';var m=document.getElementById('co-msg');if(d&&d.error){m.textContent=d.error}else{m.innerHTML='Checkout is busy. Please try again in a minute or <a href="help/contact.html">contact us</a>.'}});
      }else{
        var lines=load().map(function(i){return i.qty+' x '+i.name+' ('+i.size+', '+i.color+') '+money(i.price*i.qty)}).join('%0A');
        document.getElementById('co-msg').innerHTML='Online card checkout opens soon. In the meantime, <a href="mailto:'+window.SD_EMAIL+'?subject=ShopDress%20order&body='+lines+'%0A%0AName:%0AShipping address:">email us your order</a> and we\'ll reply with a secure payment link.';
      }
    }
  });
  /* newsletter signup: footer + home forms -> /api/subscribe (functions/api/subscribe.js) */
  document.addEventListener('submit',function(ev){
    var f=ev.target.closest('[data-nl]');if(!f)return;ev.preventDefault();
    var msg=f.querySelector('.nl-msg'),btn=f.querySelector('button'),em=f.email.value.trim();
    if(!/^[^\s@]+@[^\s@]+\.[a-z]{2,}$/i.test(em)){msg.textContent='Please enter a valid email address.';return}
    btn.disabled=true;msg.textContent='Signing you up…';
    fetch('/api/subscribe',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email:em,website:f.website.value,src:f.getAttribute('data-nl')})})
      .then(function(r){return r.json()}).then(function(d){if(d.error)throw d;msg.textContent=d.message||"You're in! Check your inbox.";f.email.value=''})
      .catch(function(d){msg.textContent=(d&&d.error)||'Signup is busy. Please try again in a minute.'})
      .then(function(){btn.disabled=false});
  });
  /* contact form (help/contact.html) -> /api/contact (functions/api/contact.js). ?topic=return picks the topic.
     If it can't be sent, the shopper's message stays in the form and a ready-filled email is offered. */
  var cf=document.querySelector('[data-contact]');
  if(cf){
    var cfStart=Date.now(),cfNote=cf.querySelector('[data-return-note]'),cfMsg=cf.querySelector('.cf-msg');
    var cfTopic=function(){cfNote.hidden=['return','wrong'].indexOf(cf.topic.value)<0};
    var cfAsk=(/[?&]topic=([a-z]+)/.exec(location.search)||[])[1];
    if(cfAsk&&cf.querySelector('option[value="'+cfAsk+'"]'))cf.topic.value=cfAsk;
    cf.topic.addEventListener('change',cfTopic);cfTopic();
    cf.addEventListener('submit',function(ev){
      ev.preventDefault();
      var b=cf.querySelector('button'),v=function(n){return cf.elements[n].value.trim()};
      var fail=function(n,t){cfMsg.className='cf-msg bad';cfMsg.textContent=t;if(n&&cf.elements[n]){cf.elements[n].setAttribute('aria-invalid','true');cf.elements[n].focus()}};
      ['name','email','message'].forEach(function(n){cf.elements[n].removeAttribute('aria-invalid')});
      if(v('name').length<2)return fail('name','Please enter your name.');
      if(!/^[^\s@]+@[^\s@]+\.[a-z]{2,}$/i.test(v('email')))return fail('email','Please enter a valid email address.');
      if(v('message').length<10)return fail('message','Please tell us a little more (at least 10 characters).');
      b.disabled=true;cfMsg.className='cf-msg';cfMsg.textContent='Sending…';
      fetch('/api/contact',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({name:v('name'),email:v('email'),order:v('order'),topic:cf.topic.value,message:v('message'),website:v('website'),ms:Date.now()-cfStart})})
        .then(function(r){return r.json()}).then(function(d){
          if(!d.ok)throw d;
          cfMsg.className='cf-msg good';cfMsg.textContent=d.message||'Thanks! We got your message.';cf.elements.message.value='';cf.elements.order.value='';
        }).catch(function(d){
          if(d&&d.error&&!d.fallback)return fail(d.field,d.error);
          var body=v('message')+'\n\nName: '+v('name')+'\nOrder: '+(v('order')||'not given'),a=document.createElement('a');
          a.href='mailto:'+cf.getAttribute('data-email')+'?subject='+encodeURIComponent('ShopDress: '+cf.topic.options[cf.topic.selectedIndex].text)+'&body='+encodeURIComponent(body);
          a.textContent='Email it to us instead';
          fail('',"We couldn't send your message. ");cfMsg.appendChild(a);
        }).then(function(){b.disabled=false});
    });
  }
  document.addEventListener('change',function(ev){var q=ev.target.getAttribute&&ev.target.getAttribute('data-q');if(q===null||q===undefined)return;var c=load();c[+q].qty=Math.max(1,parseInt(ev.target.value)||1);save(c);renderCart()});
  /* "Show more styles": reveal the next batch of cards on long department/Clearance pages */
  document.addEventListener('click',function(ev){
    var m=ev.target.closest('[data-more]');if(!m)return;
    var row=m.parentNode,g=row.previousElementSibling;if(g.hasAttribute('data-ls'))return;var step=+g.getAttribute('data-step')||48;
    var hid=g.querySelectorAll('.card.more');for(var i=0;i<Math.min(step,hid.length);i++)hid[i].classList.remove('more');
    var left=g.querySelectorAll('.card.more').length,all=g.querySelectorAll('.card').length;
    row.querySelector('[data-shown]').textContent='Showing '+(all-left)+' of '+all;if(!left)m.remove();
  });
  /* phone buy bar (product pages): hides while the main Add to cart button is on screen.
     If a size hasn't been picked yet, it scrolls up to the Size box first instead of guessing one. */
  var bar=document.querySelector('[data-buybar]'),main=document.querySelector('.pd-info [data-add]'),sz=document.getElementById('size'),picked=!sz||sz.options.length<2;
  if(bar&&main){
    if('IntersectionObserver' in window)new IntersectionObserver(function(en){bar.classList.toggle('off',en[0].isIntersecting)}).observe(main);
    var cv=document.getElementById('color'),hasC=!!document.querySelector('[data-colors]');
    function label(){var l=bar.querySelector('[data-buybar-size]');if(!l)return;var t=[];if(sz&&picked&&sz.options.length>1)t.push('Size: '+sz.value);if(hasC&&cv.value)t.push(cv.value);if(t.length)l.textContent=t.join(' · ')}
    if(sz)sz.addEventListener('change',function(){picked=true;label()});
    document.addEventListener('sd-color',label);
    bar.querySelector('[data-buy]').addEventListener('click',function(){
      if(!picked){sz.scrollIntoView({behavior:'smooth',block:'center'});sz.focus();toast('Pick your size first');return}
      main.click();
    });
  }
  /* color buttons (product pages): store the pick, show its name and swap the big photo to that color's real photo */
  var cbox=document.querySelector('[data-colors]');
  if(cbox){var big=document.querySelector('.pd-img img');
    cbox.addEventListener('change',function(ev){var r=ev.target;if(r.name!=='sd-color')return;
      document.getElementById('color').value=r.value;var n=cbox.querySelector('[data-color-name]');if(n)n.textContent=r.value;
      var src=r.getAttribute('data-img');if(big&&src){big.removeAttribute('srcset');big.src='https://wsrv.nl/?url='+encodeURIComponent(src)+'&w=1000&output=webp&q=75';big.onerror=function(){big.onerror=null;big.src=src}}
      document.dispatchEvent(new Event('sd-color'));
    });
  }
  if(document.getElementById('order-done'))save([]); /* paid: empty the cart */
  count();renderCart();
})();
/* Listing pages (departments, Clearance, Under $N): tabs + sort + "Show more", all in the browser.
   Tabs: cards say who they're for in data-for; the URL hash (#men) keeps the tab, so links can open it.
   Sort: Most popular (page order) or by data-price. "Show more" reveals 48 more styles at a time. Help: README.md */
(function(){
  var bar=document.querySelector('[data-tabs]'),sel=document.querySelector('[data-sort]');if(!bar&&!sel)return;
  var grid=document.querySelector('main .wrap > .grid');if(!grid)return;
  var more=grid.nextElementSibling&&grid.nextElementSibling.classList.contains('more-row')?grid.nextElementSibling:null;
  var step=+grid.getAttribute('data-step')||48,shown=step,tab='',sort='';
  var cards=[].slice.call(grid.querySelectorAll('.card'));cards.forEach(function(c,i){c._i=i});
  grid.setAttribute('data-ls','');/* tells the generic "Show more" handler to leave this grid to us */
  function apply(){
    var list=cards.slice();
    if(sort)list.sort(function(a,b){var d=(+a.getAttribute('data-price'))-(+b.getAttribute('data-price'));return sort==='price-desc'?-d:(d||a._i-b._i)});
    list.forEach(function(c){grid.appendChild(c)});
    var match=list.filter(function(c){return !tab||(' '+(c.getAttribute('data-for')||'')+' ').indexOf(' '+tab+' ')>=0});
    cards.forEach(function(c){c.hidden=true;c.classList.remove('more')});
    match.forEach(function(c,i){c.hidden=false;if(!tab&&i>=shown)c.classList.add('more')});
    if(more){var left=tab?0:Math.max(0,match.length-shown);more.hidden=!left;var sh=more.querySelector('[data-shown]');if(sh)sh.textContent='Showing '+(match.length-left)+' of '+match.length}
    if(bar)[].forEach.call(bar.querySelectorAll('[data-tab]'),function(b){var on=b.getAttribute('data-tab')===tab;b.classList.toggle('on',on);b.setAttribute('aria-pressed',on)});
  }
  function pickTab(id){tab=bar&&id&&bar.querySelector('[data-tab="'+id+'"]')?id:'';apply()}
  if(bar){
    bar.addEventListener('click',function(ev){var b=ev.target.closest('[data-tab]');if(!b)return;var id=b.getAttribute('data-tab');
      history.replaceState(null,'',id?'#'+id:location.pathname+location.search);pickTab(id)});
    window.addEventListener('hashchange',function(){pickTab(location.hash.slice(1))});
  }
  if(sel)sel.addEventListener('change',function(){sort=sel.value;apply()});
  if(more)more.addEventListener('click',function(ev){if(!ev.target.closest('[data-more]'))return;shown+=step;apply()});
  pickTab(location.hash.slice(1));
})();
/* Back links: go back to the exact page and scroll spot the shopper came from when it was a ShopDress page;
   otherwise (arrived from Google or a shared link) follow the link to the department or home page. */
(function(){
  var ref='';try{ref=document.referrer&&new URL(document.referrer).origin===location.origin?document.referrer:''}catch(e){}
  [].forEach.call(document.querySelectorAll('[data-back]'),function(a){
    if(ref&&history.length>1&&!/\/cart\.html/.test(location.pathname)){a.textContent='← Back';a.addEventListener('click',function(ev){ev.preventDefault();history.back()})}
  });
})();
/* Back to top: appears after scrolling down a long page */
(function(){
  var b=document.querySelector('[data-totop]');if(!b)return;
  function t(){b.hidden=window.scrollY<900}window.addEventListener('scroll',t,{passive:true});t();
  b.addEventListener('click',function(){window.scrollTo({top:0,behavior:'smooth'});var m=document.getElementById('main');if(m)m.focus({preventScroll:true})});
})();
/* Search page: searches data/search.json (every live style) by name, department and who it's for */
(function(){
  var f=document.querySelector('[data-search]');if(!f)return;
  var inp=f.querySelector('input'),out=document.querySelector('[data-search-results]'),cnt=document.querySelector('[data-search-count]'),none=document.querySelector('[data-search-empty]'),data=null;
  var q=new URLSearchParams(location.search).get('q')||'';inp.value=q;
  var hq=document.getElementById('hq');if(hq)hq.value=q;
  function esc(t){return String(t).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
  function norm(t){return t.toLowerCase().replace(/[’']/g,'').replace(/s\b/g,'')}
  function run(){
    var words=norm(inp.value.trim()).split(/\s+/).filter(Boolean);
    if(!words.length){out.innerHTML='';cnt.textContent='Type a word above to search every style.';none.hidden=true;return}
    var hits=data.filter(function(p){var h=norm(p.n+' '+p.d+' '+p.k.replace(/-/g,' ')+(p.w?' clearance':''));return words.every(function(w){return h.indexOf(w)>=0})});
    cnt.textContent=hits.length?hits.length+' style'+(hits.length>1?'s':'')+' found for “'+inp.value.trim()+'”':'';
    none.hidden=!!hits.length;
    out.innerHTML=hits.slice(0,120).map(function(p){return '<a class="card'+(p.w?' on-sale':'')+'" href="../p/'+p.i+'.html"><div class="img"><img src="'+esc(p.m)+'" alt="'+esc(p.n)+'" loading="lazy" width="300" height="400">'+(p.w?'<span class="tag">Clearance</span>':'')+'</div><div class="nm">'+esc(p.n)+'</div><div class="pr">'+(p.w?'<s>$'+p.w.toFixed(2)+'</s> ':'')+(p.f?'From ':'')+'<b>$'+p.p.toFixed(2)+'</b></div></a>'}).join('')+(hits.length>120?'<p class="hint">Showing the first 120. Add another word to narrow it down.</p>':'');
  }
  f.addEventListener('submit',function(ev){ev.preventDefault();history.replaceState(null,'','?q='+encodeURIComponent(inp.value.trim()));run()});
  inp.addEventListener('input',function(){if(data)run()});
  cnt.textContent='Loading styles…';
  fetch('../data/search.json').then(function(r){return r.json()}).then(function(d){data=d;run();if(!q)inp.focus()})
    .catch(function(){cnt.innerHTML='Search is busy right now. Please try again, or browse the departments in the menu.'});
})();

/* Shop Chambelli picks (home page + blog, above the footer): Chambelli's approved products for ShopDress, drawn in the
   Shop Amazon style. Feed: <api>/v1/carousels/<site>/<placement>. Reports CAROUSEL_LOAD, IMPRESSION and CLICK to
   <api>/v1/analytics like Chambelli's own widget. Hidden when the feed is empty. Manage: chambelli.getservices.ai/carousels */
(function(){
  var sec=document.querySelector('[data-chambelli]');if(!sec)return;
  var api=sec.getAttribute('data-api'),site=sec.getAttribute('data-site'),place=sec.getAttribute('data-placement'),tiles=sec.querySelector('.tiles');
  var sid;try{sid=sessionStorage.getItem('chambelli-session');if(!sid){sid=(crypto.randomUUID?crypto.randomUUID():String(Date.now())+Math.random());sessionStorage.setItem('chambelli-session',sid)}}catch(e){sid=String(Date.now())}
  function esc(t){return String(t==null?'':t).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}
  function track(type,p){try{fetch(api+'/v1/analytics',{method:'POST',keepalive:true,headers:{'content-type':'application/json'},body:JSON.stringify({websiteSlug:site,productId:p&&p.id,eventType:type,placement:place,position:p&&p.position,sessionId:sid})}).catch(function(){})}catch(e){}}
  function money(n,c){try{return new Intl.NumberFormat('en-US',{style:'currency',currency:c||'USD'}).format(n)}catch(e){return '$'+(+n).toFixed(2)}}
  function short(t){t=String(t||'');var w=t.split(/\s+/);return w.length>9?w.slice(0,9).join(' ')+'…':t}
  /* Saved copy first (/data/chambelli/<placement>.json, refreshed hourly by scripts/chambelli_snapshot.py, served from
     Cloudflare's cache); the live Chambelli feed only if the saved copy is missing. Help: README.md > "Shop Chambelli picks" */
  function get(u){return fetch(u).then(function(r){return r.ok?r.json():Promise.reject(r.status)})}
  get('/data/chambelli/'+encodeURIComponent(place)+'.json').then(function(d){if(!d||!Array.isArray(d.products))throw 0;return d})
    .catch(function(){return get(api+'/v1/carousels/'+encodeURIComponent(site)+'/'+encodeURIComponent(place))}).then(function(d){
    var list=(d&&d.products)||[];if(!list.length)return;
    var byId={};
    tiles.innerHTML=list.map(function(p){byId[p.id]=p;
      var url=api+'/us/p/'+encodeURIComponent(p.slug)+'?site='+encodeURIComponent(site);
      return '<a class="amz-card" data-id="'+esc(p.id)+'" href="'+esc(url)+'" target="_blank" rel="sponsored noopener"><div class="img"><img src="'+esc(p.imageUrl)+'" alt="'+esc(p.title)+'" loading="lazy" width="300" height="400"></div>'+
        '<div class="nm" title="'+esc(p.title)+'">'+esc(short(p.title))+'</div><div class="chm-pr">'+(p.compareAtPrice?'<s>'+money(p.compareAtPrice,p.currency)+'</s> ':'')+'<b>'+money(p.price,p.currency)+'</b></div><span class="amz-btn">Shop now</span></a>'}).join('');
    sec.hidden=false;tiles.dispatchEvent(new Event('scroll'));
    track('CAROUSEL_LOAD');
    tiles.addEventListener('click',function(ev){var a=ev.target.closest('.amz-card');if(a)track('CLICK',byId[a.getAttribute('data-id')])});
    if('IntersectionObserver' in window){var io=new IntersectionObserver(function(en){en.forEach(function(e){if(!e.isIntersecting)return;io.unobserve(e.target);track('IMPRESSION',byId[e.target.getAttribute('data-id')])})},{threshold:0.5});
      [].forEach.call(tiles.querySelectorAll('.amz-card'),function(c){io.observe(c)})}
  }).catch(function(){});
})();
/* Shop-by-department carousel: left/right arrows scroll one screen of tiles; each arrow hides at its end */
(function(){document.querySelectorAll('[data-car]').forEach(function(c){var t=c.querySelector('.tiles'),l=c.querySelector('.ar.l'),r=c.querySelector('.ar.r');function upd(){l.hidden=t.scrollLeft<5;r.hidden=t.scrollLeft+t.clientWidth>=t.scrollWidth-5}l.onclick=function(){t.scrollBy({left:-t.clientWidth*0.8,behavior:'smooth'})};r.onclick=function(){t.scrollBy({left:t.clientWidth*0.8,behavior:'smooth'})};t.addEventListener('scroll',upd,{passive:true});window.addEventListener('resize',upd);upd()})})();
/* Product page color + size picker (real CJ variants, data in #sd-variants, made by scripts/build.py from data/variants.json).
   Picking a color shows that color's photo and only the sizes it comes in; the price shown is the exact price of the pick.
   The pick is stored on the Add to cart button (data-vid etc.) and checkout charges that exact CJ variant. Help: README.md */
(function(){
  var el=document.getElementById('sd-variants');if(!el)return;
  var V=JSON.parse(el.textContent),buy=document.getElementById('buy'),sz=document.getElementById('size');
  var box=document.querySelector('[data-colors]'),name=document.querySelector('[data-color-name]'),price=document.querySelector('[data-pd-price]');
  var photo=document.querySelector('.pd-img img'),bar=document.querySelector('[data-buybar] b');
  var color=(V[0]||{}).c||'';
  function money(n){return '$'+(+n).toFixed(2)}
  function sizes(){return V.filter(function(v){return v.c===color})}
  function current(){var s=sz?sz.value:'';return V.find(function(v){return v.c===color&&(v.s||'One size')===s})||null}
  function show(){
    var v=current();
    if(!v){buy.removeAttribute('data-vid');buy.disabled=true;buy.textContent='Not available in this size';return}
    buy.disabled=false;buy.textContent='Add to cart';
    buy.setAttribute('data-vid',v.v);buy.setAttribute('data-color',v.c||'As pictured');buy.setAttribute('data-size',v.s||'One size');
    buy.setAttribute('data-price',v.p);buy.setAttribute('data-img',v.i||'');
    if(price)price.innerHTML=(v.w?'<s>'+money(v.w)+'</s> ':'')+'<b>'+money(v.p)+'</b>';
    if(bar)bar.textContent=money(v.p);
  }
  function pickColor(c){
    color=c;if(name)name.textContent=c;
    [].forEach.call(box.querySelectorAll('.sw'),function(b){var on=b.getAttribute('data-c')===c;b.classList.toggle('on',on);b.setAttribute('aria-pressed',on)});
    if(sz){var was=sz.value,list=sizes().map(function(v){return v.s||'One size'});
      sz.innerHTML=list.map(function(s){return '<option>'+s.replace(/[&<>]/g,'')+'</option>'}).join('');
      if(list.indexOf(was)>=0)sz.value=was;}
    var v=sizes()[0];
    if(v&&v.d&&photo){photo.removeAttribute('srcset');photo.src=v.d;photo.onerror=function(){this.onerror=null;this.src=v.i}}
    show();
  }
  if(box)box.addEventListener('click',function(ev){var b=ev.target.closest('.sw');if(b)pickColor(b.getAttribute('data-c'))});
  if(sz)sz.addEventListener('change',show);
  show();
})();
/* Holiday sale (data/config.json -> promo): hide the sale bar and home row on the end date, and the "order by" Christmas
   delivery note after its day, even if the site hasn't been rebuilt yet. Dates are midnight US Eastern. */
(function(){
  function past(iso){return iso&&Date.now()>=Date.parse(iso+'T00:00:00-05:00')}
  [].forEach.call(document.querySelectorAll('[data-late-from]'),function(el){if(past(el.getAttribute('data-late-from')))el.hidden=true});
  var bar=document.querySelector('[data-promo-end]');
  if(bar&&past(bar.getAttribute('data-promo-end'))){bar.hidden=true;var s=document.querySelector('.sec-xmas');if(s)s.hidden=true}
})();
