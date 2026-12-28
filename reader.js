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

  let config=null;
  function panel(){
    if(window.teamView)return '<p class="soft">팀 공유 중 · 원본 연결 설정과 모델 호출은 호스트 PC에서 관리해.</p>';
    if(!config)return '<p>설정을 읽는 중…</p>';
    const c=config;
    const input=(label,k,hint='',v=c[k]||'',type='text')=>'<label style="display:block;margin-top:10px">'+label+'<input name="'+k+'" type="'+type+'" autocomplete="off" placeholder="'+esc(hint)+'" value="'+esc(v)+'"></label>';
    return '<form class="panel" onsubmit="event.preventDefault();reader.configure(this)"><h2>로컬 연결</h2>'+
      input('Obsidian 보관함 · 선택','vault','C:/Notes')+
      input('OpenCode 작업 폴더','project')+input('허브 자료 폴더 · Git 외부','workspace')+
      '<h2>사내 게이트웨이</h2><p class="sub">사내 승인된 Chat Completions 전체 주소를 입력해. 주소와 모델을 모두 비우면 꺼져.</p>'+
      input('API 주소','url','https://gateway.example/v1/chat/completions')+input('모델 ID','model')+
      input('API 키 · 종료 시 삭제','token',c.hasKey?'등록됨 · 비우면 유지':'선택','','password')+
      '<label><input style="width:auto" type="checkbox" name="clear"> 저장된 키 해제</label>'+
      input('사내 CA 인증서 경로 · 선택','ca')+
      '<p class="sub">적용하면 화면을 다시 열어. 업무 변경은 먼저 저장해. 폴더 변경 시 기존 파일을 이동하지 않아.</p><button class="primary">설정 저장 후 다시 열기</button> <button type="button" class="outline" onclick="reader.test()">저장된 모델 연결 확인</button><p id="testStatus"></p></form>'+
      '<section class="panel"><h2>팀 접속</h2><p>공유를 켜면 로그인한 팀원 모두가 저장한 대화·메모 사본과 모든 업무를 보고 편집할 수 있어. 연결하지 않은 원본은 공유하지 않아.</p>'+
      (c.team?'<p>'+esc(c.team)+'</p><button class="outline" onclick="reader.team(null)">공유 중지</button>':
      '<form onsubmit="event.preventDefault();reader.team(this)">'+input('사내 고정 IPv4','ip','10.x.x.x')+input('포트','port','','8443','number')+input('이 IP가 포함된 인증서 경로 · PEM','cert')+input('서버 개인 키 경로 · PEM','key')+'<button class="primary">팀 공유 시작</button></form>')+'</section>'
  }
  async function configure(form){
    const values=Object.fromEntries(new FormData(form));
    if(!confirm('저장하지 않은 업무 변경은 사라져. 설정을 적용하고 다시 열까?'))return;
    try{await input('/settings',JSON.stringify(values));location.reload()}catch(e){toast(e.message)}
  }
  async function team(form){
    try{
      const r=await input('/team',JSON.stringify(form?Object.fromEntries(new FormData(form)):{stop:true}));
      config.team=r.team||'';render();
      if(r.team)modal('팀 접속 정보','<p>주소 · '+esc(r.team)+'</p><p>사용자 이름 · team</p><p>임시 비밀번호 · <code>'+esc(r.password)+'</code></p><small>승인된 팀원에게만 전달해. 닫으면 비밀번호를 다시 볼 수 없어. 공유를 껐다 켜면 변경돼.</small>');
      else toast('팀 공유를 중지했어.')
    }catch(e){toast(e.message)}
  }
  async function test(){
    const label=$('#testStatus');
    label.textContent='저장한 주소로 OK 응답 요청 중…';
    try{await input('/analyze',JSON.stringify({kind:'test',content:'Reply OK'}));label.textContent='모델 응답 확인 완료'}
    catch(e){label.textContent=e.message}
  }
  async function setup(){
    if(window.teamView){go(8);return}
    try{config=await input('/settings','');if(config.vault)await mix.scan(config.vault);if(page===7)render()}catch(e){toast(e.message)}
  }
  function mount() {
    $('.navfoot').textContent = window.teamView?'팀 공유 · 예시 포함':config?.team?'팀 공유 중':'로컬 조회 · 예시 포함';
    if(page===2&&filter&&(window.teamView||filter===2)){
      $('article').innerHTML='<h1>활동 기록</h1>'+tabs(['전체 예시','OpenCode','ChatGPT','Obsidian'])+mix.sharedActivity(filter);return
    }
    if(page===2&&filter===3){
      $('article').innerHTML='<h1>활동 기록</h1>'+tabs(['전체 예시','OpenCode','ChatGPT','Obsidian'])+mix.notesView();
      mix.noteList();return
    }
    if(page===1)$('article').insertAdjacentHTML('afterbegin','<button class="outline" onclick="mix.saveLocal()">업무 저장</button> <small>예시 할 일 포함</small>');

    if (!active()) return;
    $('article').innerHTML = '<h1>활동 기록</h1><p class="lead">이 PC의 OpenCode 기록을 읽습니다. 대화를 열면 통합 맥락에 연결할 수 있어.</p>'+
      tabs(['전체 예시','OpenCode','ChatGPT','Obsidian'])+'<div id="oc"></div>';
    if (loaded) $('article .lead').textContent += ' 마지막 조회 '+loaded;
    if (sessions===null && !busy && !error) load();
    else show();
  }
  return {
    input,setup,panel,configure,team,test,connect(){if(current&&!error&&!busy)mix.attachSession(current,messages)},
    refresh(){
      if(window.teamView)return mix.reload();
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
if(!window.teamView)go(2);
mix.restore().then(()=>{reader.setup();localDesk.refresh()});

if(typeof setInterval==='function')setInterval(mix.checkUpdates,20000);
