// Loaded only by the local Python server.
window.reader = (() => {
  const key = 'LOCAL_KEY';
  let sessions = null, current = null, messages = [], busy = false, error = '';
  let query = '', titleFilter = '', pos = 0, loaded = '';
  const limit = 30;
  const active = () => page === 2 && filter === 1;

  async function input(path,body){
    const res = await fetch(path,{method:'POST',headers:{'X-Hub-Key':key},body});
    const data = await res.json();
    if(!res.ok)throw Error(data.error || '입력 파일을 확인해.');
    return data;
  }

  function date(value) {
    if (!value) return '';
    const d = new Date(value);
    return isNaN(d) ? '' : d.toLocaleString('ko-KR');
  }

  async function load(session = null) {
    if (busy) return;
    busy = true;
    error = '';
    current = session;
    if (active()) show();
    try {
      const res = await fetch(session ? '/conversation' : '/sessions', {
        method:'POST', headers:{'X-Hub-Key':key}, body:session ? session.id : ''
      });
      const rows = await res.json();
      if (!res.ok) throw Error(rows.error);
      if (session) {
        messages = rows;
        pos = Math.max(0, Math.ceil(rows.length / limit) - 1);
      } else {
        sessions = rows;
        messages = [];
      }
      query = '';
      loaded = new Date().toLocaleTimeString('ko-KR');
    } catch (e) {
      error = e.message;
    } finally {
      busy = false;
      if (active()) render();
    }
  }

  function draw() {
    const target = $('#matches');
    if (!target) return;
    const term = (current ? query : titleFilter).trim().toLowerCase();
    if (!current) {
      target.innerHTML = list(sessions, (s,i) =>
        '<div class="item"><div class="grow"><button onclick="reader.open('+i+')">'+esc(s.title)+'</button><div class="sub">'+esc(categoryOf(s.title))+' · '+esc(date(s.updated))+'</div></div>'+icon('next')+'</div>',
        s => (s.title+' '+categoryOf(s.title)).toLowerCase().includes(term));
      return;
    }
    const found = messages.map((m,i)=>i).filter(i=>!term || messages[i].text.toLowerCase().includes(term));
    const last = Math.max(0,Math.ceil(found.length/limit)-1);
    pos = Math.min(pos,last);
    target.innerHTML = '<div class="flex"><small>메시지 '+found.length+'개 · '+(pos+1)+' / '+(last+1)+'</small>'+
      '<button class="outline right" '+(!pos?'disabled':'')+' onclick="reader.turn(-1)">이전</button>'+
      '<button class="outline" '+(pos>=last?'disabled':'')+' onclick="reader.turn(1)">다음</button></div>'+
      found.slice(pos*limit,(pos+1)*limit).map(i=>{
        const m = messages[i];
        return '<section class="panel" id="msg'+i+'"><div class="flex"><strong>'+(m.role==='user'?'나':'OpenCode')+'</strong><small>'+esc(date(m.created))+'</small>'+
          (term?'<button class="outline right" onclick="reader.context('+i+')">앞뒤 보기</button>':'')+
          '</div><div style="white-space:pre-wrap;overflow-wrap:anywhere;margin-top:10px">'+esc(m.text)+'</div></section>';
      }).join('') + (found.length?'':empty);
  }

  function show() {
    const view = $('#oc');
    if (!view) return;
    view.innerHTML = '<div class="flex">'+(current?'<button class="outline" onclick="reader.back()">목록</button>':'')+
      '<strong class="grow">'+(current?esc(current.title):'OpenCode 세션')+'</strong><button class="outline" onclick="reader.reload()" '+(busy?'disabled':'')+'>다시 읽기</button></div>';
    if (busy) {view.innerHTML+='<p>불러오는 중…</p>';return}
    if (error) {view.innerHTML+='<p role="alert">'+esc(error)+'</p>';return}
    view.innerHTML += '<p class="lead">'+(current?'사용자와 모델의 대화만 표시 · 한 페이지에 30개':'세션을 선택하면 대화가 열려요.')+'</p>'+
      '<input id="ocSearch" aria-label="검색" placeholder="'+(current?'이 대화 전체 검색':'세션 제목 검색')+'"><div id="matches"></div>';
    if(current&&messages.length){
      const request=messages.find(m=>m.role==='user')?.text||'';
      const result=messages.filter(m=>m.role==='assistant').pop()?.text||'';
      view.querySelector?.('input')?.insertAdjacentHTML('beforebegin',
        '<section class="soft" style="overflow-wrap:anywhere"><b>'+esc(categoryOf(current.title+' '+request))+
        '</b><p>첫 요청 · '+esc(request.slice(0,180))+'</p><p>마지막 답변 · '+esc(result.slice(0,240))+
        '</p><button class="outline" onclick="reader.connect()">통합 맥락에 연결 · '+esc(mix.groupName())+'</button></section>');
    }
    const input = $('#ocSearch');
    input.value = current?query:titleFilter;
    input.oninput = () => {
      if(current){query=input.value;pos=0}else titleFilter=input.value;
      draw();
    };
    draw();
  }

  function mount() {
    $('.navfoot').textContent = '로컬 조회 · 예시 포함';
    if(page===2&&filter===3){
      $('article').innerHTML='<h1>활동 기록</h1>'+tabs(['전체 예시','OpenCode','ChatGPT 예시','Obsidian'])+mix.notesView();
      mix.noteList();return
    }
    if(page===1)$('article').insertAdjacentHTML('afterbegin','<small>예시 데이터</small>');

    if (page === 7) {
      const rows=$('article').querySelectorAll('.item');
      rows[0].querySelector('.pill').textContent=mix.connected()?'연결됨':'경로 입력';
      $('article .lead').textContent='보관함 경로는 허브 서버를 종료할 때까지 유지돼.';
      $('article .lead').insertAdjacentHTML('afterend',mix.settings());
      const row = rows[1];
      if (row) row.querySelector('.pill').textContent = '활동 기록에서 조회';
    }
    if (!active()) return;
    $('article').innerHTML = '<h1>활동 기록</h1><p class="lead">이 PC의 OpenCode 기록을 읽습니다. 대화를 열면 통합 맥락에 연결할 수 있어.</p>'+
      tabs(['전체 예시','OpenCode','ChatGPT 예시','Obsidian'])+'<div id="oc"></div>';
    if (loaded) $('article .lead').textContent += ' 마지막 조회 '+loaded;
    if (sessions===null && !busy && !error) load();
    else show();
  }
  return {
    input,connect(){if(current&&!error&&!busy)mix.attachSession(current,messages)},
    refresh(){
      if(mix.connected())mix.scan();
      if(busy) return toast('세션을 읽고 있어.');
      load().then(()=>toast(error || 'OpenCode 세션 목록 갱신 완료'));
    },
    mount, open:i=>load(sessions[i]), reload:()=>load(current),
    back(){if (!busy){current=null;messages=[];error='';show()}},
    turn(n){pos+=n;draw();$('#oc').scrollIntoView()},
    context(i){query='';pos=Math.floor(i/limit);show();$('#msg'+i).scrollIntoView({block:'center'})}
  };
})();
go(2);
localDesk.refresh();
mix.restore();
