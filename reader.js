// Loaded only by the local Python server.
window.reader = (() => {
  const key = 'LOCAL_KEY';
  let desktop = typeof mix!=='undefined'&&!!mix.syncSession;
  let sessions = null, current = null, messages = [], busy = false, error = '';
  let query = '', titleFilter = '', pos = 0, loaded = '';
  const limit = 12;
  const active = () => page === 2 && filter === 1;

  async function input(path,body,team){
    const headers={'X-Hub-Key':key};
    if(team&&!window.teamView&&config?.autoAnalysis)headers['X-Team-Code']=encodeURIComponent(JSON.stringify(team));
    const res = await fetch(path,{method:'POST',headers,body});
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
      const res = await fetch((desktop ? '/desktop-' : '/') + (session ? 'conversation' : 'sessions'), {
        method:'POST', headers:{'X-Hub-Key':key}, body:session ? session.id : ''
      });
      const rows = await res.json();
      if (!res.ok) throw Error(rows.error);
      if (session) {
        messages = rows;
        pos = 0;
      } else {
        sessions = rows.slice().sort((a,b)=>(epoch(b.updated)||0)-(epoch(a.updated)||0));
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
      if (desktop && !sessions?.length) {
        target.innerHTML='<p>이 PC의 OpenCode DB에 보관 처리되지 않은 대화방이 없어. 앱에서 사용하는 서버와 DB 위치를 확인해.</p>';
        return;
      }
      if (!sessions?.length) {
        target.innerHTML = '<section class="soft"><b>OpenCode가 세션 0개를 반환했어.</b>'+
          '<p>OpenCode를 실행한 터미널에서 pwd를 입력해. 아래 작업 폴더와 다르면 설정에서 변경해.</p>'+
          '<pre>'+esc(config?.project || '설정에서 작업 폴더 확인')+'</pre>'+
          '<button class="outline" onclick="go(7)">연결 설정 열기</button>'+
          '<p>같은 폴더라면 아래 명령으로 목록을 확인해. 터미널에만 세션이 보이면 그 터미널에서 run.bat을 실행해 봐.</p>'+
          '<code>opencode session list --format json</code></section>';
        return;
      }
      target.innerHTML = list(sessions, (s,i) =>
        '<div class="item"><div class="grow"><button onclick="reader.open('+i+')">'+esc(s.title)+'</button><div class="sub">'+esc(date(s.updated))+(s.directory?'<br>'+esc(s.directory):'')+'</div></div>'+icon('next')+'</div>',
        s => (s.title+' '+categoryOf(s.title)+' '+(s.directory||'')).toLowerCase().includes(term));
      if(term && !sessions.some(s => (s.title+' '+categoryOf(s.title)+' '+(s.directory||'')).toLowerCase().includes(term)))
        target.innerHTML='<p>세션 '+sessions.length+'개 중 검색 결과가 없어. <button class="outline" onclick="reader.clearSearch()">검색 초기화</button></p>';
      return;
    }
    const turns=mix.dialogueFor?.(current.id,current.updated)||[];
    if(!turns.length){
      target.innerHTML='<p class="soft">'+esc(analysisHint('dialogue_summary'))+'</p>';
      return;
    }
    const found=turns.filter(t=>!term||(t.question+' '+t.answer).toLowerCase().includes(term));
    const last=Math.max(0,Math.ceil(found.length/limit)-1);
    pos=Math.min(pos,last);
    target.innerHTML='<div class="flex"><small>질문·답변 '+found.length+'쌍 · '+(pos+1)+' / '+(last+1)+'</small>'+
      '<button class="outline right" '+(!pos?'disabled':'')+' onclick="reader.turn(-1)">이전</button>'+
      '<button class="outline" '+(pos>=last?'disabled':'')+' onclick="reader.turn(1)">다음</button></div>'+
      found.slice(pos*limit,(pos+1)*limit).map(t=>dialogueTurn(t,'OpenCode')).join('')+(found.length?'':empty);

  }

  function show() {
    const view = $('#oc');
    if (!view) return;
    view.innerHTML = '<div class="flex">'+(current?'<button class="outline" onclick="reader.back()">목록</button>':'')+
      '<strong class="grow">'+(current?esc(current.title):'OpenCode 세션')+'</strong><button class="outline" onclick="reader.reload()" '+(busy?'disabled':'')+'>다시 읽기</button></div>';
    if (!current) view.innerHTML+='<div class="flex"><button class="outline" onclick="reader.switchSource()" '+(busy?'disabled':'')+'>'+(desktop?'작업 폴더로 돌아가기':'모든 로컬 대화방 보기')+'</button><small>'+(desktop?'모든 로컬 대화방 · 보관함과 하위 세션 제외':'작업 폴더 · CLI')+(!busy&&!error&&sessions?' · '+sessions.length+'개':'')+'</small></div>';
    if (busy) {view.innerHTML+='<p>불러오는 중…</p>';return}
    if (error) {view.innerHTML+='<p role="alert">'+esc(error)+'</p>';return}
    view.innerHTML += '<p class="lead">'+(current?'질문과 답변의 핵심 요약 · 시간순':'세션을 열면 질문과 답변의 요약을 확인할 수 있어.')+'</p>'+
      '<input id="ocSearch" aria-label="검색" placeholder="'+(current?'이 대화의 요약 검색':'세션 제목이나 업무 분야 검색')+'"><div id="matches"></div>';
    if(current&&messages.length&&(!desktop||mix.excluded?.({type:'OpenCode',id:current.id}))){
      view.innerHTML+='<button class="outline" onclick="reader.connect()">대화 연결 후 요약</button>';
    }

    const input = $('#ocSearch');
    input.value = current?query:titleFilter;
    input.oninput = () => {
      if(current){query=input.value;pos=0}else titleFilter=input.value;
      draw();
    };
    draw();
  }

  let updateIssue='';
  function setIssue(value){
    updateIssue=value;
    const node=$('#updateIssue');
    if(node)node.textContent=value;
  }
  let lastCheck="",config=null,checking=false,formDirty=false,offer=null;
  document.addEventListener('input',e=>{
    if(page===7||e.target?.matches?.('textarea'))formDirty=true
  });
  function blocked(r){
    return running||syncing||r.sharing||r.modified?.length||busy||formDirty||$('dialog').open||mix.unsaved()||localDesk.pending()
  }
  function offerPanel(){
    if(!offer?.next)return '';
    const sharing=config?.team||offer.sharing;
    return '<div class="soft" style="margin-top:10px"><strong>새 버전 '+esc(offer.next)+'</strong>'+
      '<p class="sub">'+(sharing?'팀 공유를 중지하면 적용할 수 있어.':running?'AI 분석이 끝나거나 중지한 후 적용해.':'다운로드 및 검증 완료 · 적용하면 허브가 재시작돼.')+'</p>'+
      '<button class="primary" onclick="reader.openUpdate()">적용하기</button></div>'
  }
  function updateControls(){
    const node=$('#updateOffer');if(node)node.innerHTML=offerPanel();
    mountFooter()
  }
  function openUpdate(){
    const r=offer;
    if(!r?.next){return checkUpdate(true)}
    const sharing=config?.team||r.sharing;
    modal('Workspace Hub 업데이트','<p>'+esc(lastCheck)+'</p><b>'+esc(r.file)+'</b><p>변경 파일</p><pre>'+esc((r.changed||[]).join(' · '))+'</pre>'+
      (r.modified?.length?'<p>직접 수정한 파일도 백업 후 교체돼.</p><pre>'+esc(r.modified.join(' · '))+'</pre>':'')+
      '<details><summary>배포 검증 정보</summary><small>ZIP SHA-256</small><pre>'+esc(r.digest||'')+'</pre><p>파일 일치 여부를 검사했어. 배포자 서명은 확인하지 않아.</p></details>'+
      (sharing?'<p>팀 공유 중이야. 중지한 후 업데이트할 수 있어.</p><button class="outline" onclick="reader.stopSharingForUpdate()">팀 공유 중지 후 확인</button>':
        '<p>업무를 먼저 저장해. 적용하면 허브가 재시작돼.</p>'+
        (running?'<button class="outline" onclick="reader.stopAnalysis()">분석 중지</button> ':'')+
        '<button class="primary" onclick="reader.install(this)">적용하기 · 백업 후 재시작</button>'))
  }
  async function stopSharingForUpdate(){
    closeBox();await team(null);await checkUpdate(true)
  }
  async function checkUpdate(manual=false,background=false){
    if(window.teamView||$('dialog').open)return;
    if(checking){if(manual){if(offer?.next)openUpdate();else toast('배포본을 확인 중이야. 잠시 후 다시 확인해.')}return}
    checking=true;
    try{
      const r=await input(manual?'/check-github':'/update','');
      offer=r;
      const status=$('#updateStatus');
      const details=[r.diagnostic,...new Set(r.localErrors||[])].filter(Boolean);
      const mode=config?.windowsProxy?'Windows 프록시':'Python';
      setIssue(r.connected===false?'허브 업데이트 확인 실패 · '+mode+' · '+r.diagnostic+' · 기존 버전 유지':r.connected?'':updateIssue);
      const summary=[r.connected?'GitHub 연결됨 · '+mode:r.connected===false?mode:'','설치 버전 '+r.build,
        r.localBuild?'로컬 ZIP 검증 성공 · '+r.localBuild:'',
        r.next?'새 버전 '+r.next:r.localBuild&&r.localBuild<=r.build?'로컬 ZIP은 이미 설치된 버전 또는 이전 버전':r.connected===false?'온라인 버전 확인 불가':r.connected?'새 버전 없음':'로컬 ZIP만 확인',
        ...details].filter(Boolean).join(' · ');
      lastCheck=summary;
      if(status)status.textContent=summary;
      updateControls();
      if(!r.next){
        if(!background&&(manual||r.skipped||r.connected===false))
          toast(r.connected===false?'허브 업데이트 확인 실패 · 설정에서 원인 확인':'허브 업데이트 · '+(details[0]||summary));
        return
      }
      if(!manual&&config?.autoUpdate&&r.online&&!blocked(r)){
        toast('새 버전 적용 후 허브를 다시 시작해.');
        await applyUpdate(r);return
      }
      if(background||$('dialog').open)return;
      openUpdate();
    }catch(e){
      lastCheck='허브 업데이트 · '+e.message;
      setIssue(lastCheck);
      const node=$('#updateStatus');if(node)node.textContent=lastCheck;
      if(!background)toast(lastCheck)
    }finally{checking=false}
  }
  async function applyUpdate(r){
    if(typeof repos!=='undefined')await repos.saveLinks();
    const result=await input('/update',JSON.stringify({stamp:r.stamp}));
    modal('업데이트 적용 완료','<p>새 브라우저 탭이 열리면 기존 탭은 닫아. 열리지 않으면 터미널 주소를 확인하거나 run.bat을 다시 실행해.</p><pre>'+esc(result.backup)+'</pre>')
  }
  async function install(button){
    if(checking)return toast('배포 확인 중이야. 끝나면 적용해.');
    if(running)return toast('분석이 끝나거나 중지한 뒤 업데이트해.');
    if(!offer?.stamp||!confirm('신뢰하는 ZIP이고 업무를 저장했다면 확인을 눌러. 허브 실행 코드가 교체돼.'))return;
    button.disabled=true;
    try{await applyUpdate(offer)}catch(e){button.disabled=false;toast(e.message)}
  }
  function panel(){
    if(window.teamView)return '<p class="soft">팀 공유 중 · 원본 연결 설정과 모델 호출은 호스트 PC에서 관리해.</p>';
    if(!config)return '<p>설정을 읽는 중…</p>';
    const c=config;
    const input=(label,k,hint='',v=c[k]||'',type='text')=>'<label class="setting-field">'+label+'<input name="'+k+'" type="'+type+'" autocomplete="off" placeholder="'+esc(hint)+'" value="'+esc(v)+'"></label>';
    return (c.pathWarning?'<p role="alert">'+esc(c.pathWarning)+'</p>':'')+'<form class="panel" onsubmit="event.preventDefault();reader.configure(this)"><details class="fold"><summary>로컬 연결</summary><small>2026-12-24.md 형식의 기존 메모와 새 메모는 1분마다 자동 연결돼. 업무 저장 시 본문도 팀과 공유돼.</small>'+
      input('ChatGPT 프로젝트 이름 · 선택','gptProject','가져올 프로젝트 이름')+
      '<small>입력하면 같은 프로젝트 이름이 적힌 작업 기록만 새로 가져와. 기존 저장본은 유지돼.</small>'+
      input('Obsidian 보관함 · 선택','vault','C:/Notes')+
      input('OpenCode 작업 폴더','project')+
      '<small>평소 OpenCode를 실행하는 폴더를 입력해. 변경하면 설정을 먼저 저장해.</small>'+
      '<div><button type="button" class="outline" onclick="reader.checkSessions(this)">저장된 폴더에서 세션 확인</button></div><p id="sessionStatus" role="status"></p>'+
      input('허브 자료 폴더 · Git 외부','workspace')+
      '</details><details class="fold"><summary>사내 게이트웨이 · AI 분석</summary><p class="sub">API 주소가 /v1로 끝나면 요청할 때 /chat/completions를 자동으로 붙여. 전체 주소도 그대로 쓸 수 있어. 주소와 모델을 모두 비우면 꺼져.</p>'+
      input('API 주소','url','https://gateway.example/v1/chat/completions')+input('모델 ID','model')+
      input('API 키 · '+(c.persistent?'Windows 자격 증명 관리자':'이 환경에서는 실행 중에만 유지'),'token',c.hasKey?(c.savedKey?'•••••••• · 저장됨 · 비우면 유지':'•••••••• · 사용 중'):'선택','','password')+
      '<small>'+esc(c.keyWarning||'키를 바꾸려면 새 키를 입력해. 저장한 키는 화면에 다시 표시하지 않아.')+'</small>'+
      '<label><input style="width:auto" type="checkbox" name="clear"> 현재 주소의 저장된 키 삭제</label>'+
      input('사내 CA 인증서 경로 · 선택','ca')+
      '<label><input type="checkbox" name="autoAnalysis" '+(c.autoAnalysis?'checked':'')+'> 사내 모델로 대화와 저장소 코드 자동 분석</label>'+
      '<label><input style="width:auto" type="checkbox" name="localAnalysis" '+(c.localAnalysis?'checked':'')+'> 일일 메모와 연결한 메모 본문, 문서 정보도 사내 AI에 포함</label>'+
      '<p class="sub">처음에는 연결된 모든 OpenCode 대화 원문을 분석해. 이후 변경을 감지하면 추가·변경분을 분석해. 최신 커밋의 제목과 코드 변경 일부를 먼저 요약해. 업무 종합 시 연결된 GPT 작업 기록과 Git 변경 목록도 위 게이트웨이에 보내. 내 저장소와 팀 저장소는 첫 조회 때 지원하는 코드 본문을 보내고 이후에는 변경 부분과 이전 요약을 보내. 비교용 코드와 요약은 허브 자료 폴더에 저장해.</p>'+
      '<button type="button" class="outline" onclick="reader.test()">저장된 모델 연결 확인</button><p id="testStatus"></p></details><details class="fold"><summary>허브 자동 업데이트</summary><label><input type="checkbox" style="width:auto" name="windowsProxy" '+(c.windowsProxy?'checked':'')+'> Windows 프록시 인증 사용 (407)</label><p class="sub">회사에서 관리하는 Windows 프록시에서만 켜줘. 허브 업데이트와 공개 저장소 자동 조회에 현재 로그인 계정을 사용해. 별도의 비밀번호 입력은 없어. 아래에서 설정을 저장한 뒤 연결을 확인해.</p>'+
      '<label><input type="checkbox" style="width:auto" name="autoUpdate" '+(c.autoUpdate?'checked':'')+'> GitHub에서 새 버전 다운로드 후 자동 재시작</label><p class="sub">호스트 탭에서 시작할 때, 10분마다, 전체 새로고침 때 공개 저장소 aehyemin/workspace_hub의 main ZIP을 확인해. 팀 공유 중이거나 저장하지 않은 작업이 있으면 적용을 보류해.</p>'+
      '<p class="sub">업무 변경은 먼저 저장해. 폴더 변경 시 기존 파일을 이동하지 않아.</p></details><button class="primary">연결 설정 저장 후 다시 열기</button> </form>'+
      '<details class="fold" '+(offer?.next?'open':'')+'><summary>허브 수동 업데이트'+(offer?.next?' · 새 버전 '+esc(offer.next):'')+'</summary><p>직접 다운로드가 막혀 있으면 workspace_hub-main.zip을 아래 폴더에 넣고 전체 새로고침을 눌러.</p><pre>'+esc(c.workspace+'/Updates')+'</pre><p id="updateStatus" role="status">'+esc(lastCheck)+'</p><div id="updateOffer">'+offerPanel()+'</div><button class="outline" onclick="reader.checkUpdate(true)">GitHub 연결 및 업데이트 확인</button></details>'+
      '<details class="fold" '+(c.team?'open':'')+'><summary>팀 접속</summary><p>접속한 사람은 모두 저장한 대화 요약·메모와 모든 업무를 보고 편집할 수 있어. 연결하지 않은 원본은 공유하지 않아.</p>'+
      (c.team?'<div id="teamActive">'+teamInfo()+'<button class="outline" onclick="reader.team(null)">공유 중지</button></div>':
      '<form onsubmit="event.preventDefault();reader.team(this)">'+input('이 노트북의 고정 IPv4','ip','노트북에 할당된 주소')+'<p class="sub">기본 허용 범위는 이 IP와 같은 /24 대역이야. 예를 들어 10.1.2.3이면 10.1.2.0/24가 허용돼.</p><details><summary>사내 대역 직접 설정 · 선택</summary>'+input('허용 대역 전체 · 쉼표로 구분','peers','10.1.2.0/24, 10.2.3.0/24')+'<small>입력한 대역으로 기본 범위를 교체해. 사내에서 확인된 대역만 입력해.</small></details>'+input('포트','port','','8443','number')+
      '<button type="button" class="outline" onclick="reader.probe(this.form)">3분 연결 테스트</button><p class="sub">인증서 없이 접속만 시험해. 업무 자료와 로그인 화면은 열리지 않아.</p><div id="probeResult" role="status"></div>'+
      '<label>접속 방식<select name="protocol" onchange="reader.protocol(this.form)"><option value="https">HTTPS · 인증서 사용</option><option value="http">HTTP · 로그인 없이 바로 접속</option></select></label>'+
      '<div data-cert>'+input('이 IP가 포함된 인증서 경로 · PEM','cert')+input('서버 개인 키 경로 · PEM','key')+'</div>'+
      '<div data-http hidden><p class="soft"><b>암호화되지 않는 연결</b><br>허용 대역에서는 누구나 로그인 없이 저장된 대화 요약·메모와 모든 업무를 보고 편집할 수 있어. 전송 내용도 암호화되지 않아.</p><label>공유 시간<select name="minutes"><option value="30">30분</option><option value="120">2시간</option><option value="0">직접 중지할 때까지</option></select></label></div>'+'<button class="primary">팀 공유 시작</button></form>')+'</details>'
  }
  async function configure(form){
    if(running)return toast('홈에서 분석을 중지한 후 설정을 변경해.');
    const values=Object.fromEntries(new FormData(form));
    const note=values.autoAnalysis?'자동 분석에 사용할 서버와 모델을 확인해.\n'+values.url+' · '+values.model+'\n연결된 대화 원문과 GPT 기록, Git 변경 목록, 내 저장소와 팀 저장소 코드, 변경 내용이 이 서버로 전송돼.\n':'';
    if(!confirm(note+(values.autoAnalysis&&values.localAnalysis?'기존·신규 일일 메모와 연결한 메모 본문, 문서 경로·크기·수정 시각도 사내 AI에 전송해.\n':'')+'저장하지 않은 업무 변경은 사라져. 설정을 적용하고 다시 열까?'))return;
    try{await repos.saveLinks();await input('/settings',JSON.stringify(values));location.reload()}catch(e){toast(e.message)}
  }
  async function probe(form){
    const box=$('#probeResult');
    try{
      if(!form){await input('/probe','{"stop":true}');box.textContent='연결 테스트 종료';return}
      const {ip,port,peers}=Object.fromEntries(new FormData(form));
      const r=await input('/probe',JSON.stringify({ip,port,peers}));
      box.innerHTML='<p>허용 대역 · '+esc(r.scope)+'</p><p>팀원 PC에서 아래 주소를 3분 안에 열어. 연결 성공 문구가 뜨면 테스트 종료를 눌러.</p><pre>'+esc(r.url)+'</pre><button type="button" class="outline" onclick="reader.probe(null)">테스트 종료</button>';
    }catch(e){box.textContent=e.message}
  }
  function protocol(form){
    const plain=form.elements.protocol.value==='http';
    form.querySelector('[data-cert]').hidden=plain;
    form.querySelector('[data-http]').hidden=!plain;
  }
  function teamInfo(){
    const c=config;
    return '<p><b>'+esc(c.team)+'</b></p><p>허용 대역 · '+esc(c.teamScope)+'</p>'+
      (c.team.startsWith('http://')?'<p><b>HTTP · 로그인과 암호화 없이 공유 중</b> · '+(c.teamUntil?esc(new Date(c.teamUntil).toLocaleString('ko-KR'))+' 종료':'직접 중지할 때까지')+'</p>':'');
  }
  let expiry;
  function watchTeam(){
    clearTimeout(expiry);
    if(!config?.teamUntil)return;
    expiry=setTimeout(async()=>{
      try{
        const c=await input('/settings','');
        Object.assign(config,{team:c.team,teamScope:c.teamScope,teamUntil:c.teamUntil});
        if(c.team){watchTeam();return}
        if(page===7&&!formDirty)render();
        else if(page===7){
          const box=$('#teamActive');if(box)box.innerHTML='<p>공유가 종료됐어. 설정을 다시 열어.</p>';
        }else mountFooter();
        toast('HTTP 팀 공유가 종료됐어.');
      }catch{toast('설정에서 팀 공유 상태를 확인해.')}
    },Math.max(1000,config.teamUntil-Date.now()+500));
  }
  async function team(form){
    try{
      const values=form?Object.fromEntries(new FormData(form)):{stop:true};
      if(values.protocol==='http'){
        delete values.cert;delete values.key;
        const preview=await input('/team',JSON.stringify({...values,preview:true}));
        const duration=values.minutes==='0'?'직접 중지할 때까지':values.minutes+'분';
        if(!confirm('HTTP 팀 공유 · '+duration+'\n'+preview.team+'\n허용 대역 · '+preview.scope+
          '\n\n허용 대역에서는 누구나 로그인 없이 저장된 모든 업무·대화 요약·메모를 보고 편집할 수 있어. 암호화되지 않아 전송 내용을 가로채거나 바꿀 수 있어.\n\n사내에서 허용한 환경과 자료로 공유를 시작할까?'))return;
        values.acknowledge=true;
      }
      const r=await input('/team',JSON.stringify(values));
      Object.assign(config,{team:r.team||'',teamScope:r.scope||'',teamUntil:r.until||0});
      watchTeam();render();
      if(r.team)modal('팀 접속 정보',teamInfo()+(r.password?'<p>사용자 이름 · team</p><p>임시 비밀번호 · <code>'+esc(r.password)+'</code></p><small>승인된 팀원에게만 전달해. 닫으면 비밀번호를 다시 볼 수 없어. 공유를 껐다 켜면 변경돼.</small>':'<p>팀원은 위 주소를 열면 바로 접속돼. 별도 로그인은 없어.</p>'));
      else toast('팀 공유를 중지했어.')
    }catch(e){toast(e.message)}
  }
  async function test(){
    const label=$('#testStatus');
    const form=label.closest?.('form');
    if(form&&['url','model','token','ca'].some(k=>form.elements[k].value.trim()!==(k==='token'?'':config[k]||''))){
      label.textContent='주소, 모델 또는 키를 변경했어. 먼저 설정을 저장하고 다시 확인해.';return
    }
    label.textContent='저장한 주소로 OK 응답 요청 중…';
    try{await input('/analyze',JSON.stringify({kind:'test',content:'Reply OK'}));label.textContent='모델 응답 확인 완료'}
    catch(e){label.textContent=e.message}
  }
  let running=false,jobKey='',stopRequested=false,modelStatus='';
  const issues=new Map();
  let phase='',lastProblem='';
  function analysisHint(kind,who){
    if(window.teamView)return '호스트에서 분석한 뒤 업무 저장을 누르면 여기에 보여.';
    if(!config)return '분석 설정 확인 중…';
    if(!config.autoAnalysis)return '설정 → 사내 게이트웨이에서 자동 분석을 켜고 전체 새로고침해.';
    if(issues.has(kind))return issues.get(kind);
    if(stopRequested)return '분석을 중지했어. 전체 새로고침으로 이어서 처리해.';
    if(running)return phase===kind?'사내 AI가 요약 중이야.':kind==='person_summary'?'저장소와 대화를 분석한 뒤 사람별 요약을 시작해.':kind==='dialogue_summary'?'업무 요약 완료 후 질문과 답변을 순서대로 요약해.':'저장소 확인 중이야.';
    if(lastProblem)return lastProblem;
    if(kind==='person_summary'){
      const list=repos.data.filter(r=>assignee(r)===who);
      if(list.some(r=>repos.errors.has(r.repo+'@'+r.branch)))return '저장소를 읽지 못했어. 업데이트에서 연결 오류를 확인해.';
      if(list.length&&list.every(r=>!r.files&&!r.timedCommit))return '업데이트에서 자동 조회를 켜거나 저장소 ZIP을 가져와.';
      if(list.length&&list.every(r=>!r.codeCurrent&&!r.subject&&!r.history?.length))return '저장소 코드를 다시 불러와야 해. 전체 새로고침하거나 최신 ZIP을 선택해.';
      return '사람별 요약에 쓸 분석 결과가 없어. 전체 새로고침 후 분석 상태를 확인해.'
    }
    return '전체 새로고침으로 커밋 요약을 다시 시도해.'
  }
  function showModelStatus(message){
    modelStatus=message;
    const node=$('#analysisStatus');
    if(node)node.textContent=message;
    const btn=$('#analysisStop');if(btn)btn.hidden=!running;
  }
  function analysisPanel(){
    if(!config?.autoAnalysis)return '<p class="sub"><button class="link" onclick="go(7)">사내 모델 자동 분석 설정</button></p>';
    return '<p id="analysisStatus" role="status">'+esc(modelStatus||'사내 모델 대기 중')+'</p>'+
      '<button id="analysisStop" class="outline" '+(running?'':'hidden')+' onclick="reader.stopAnalysis()">분석 중지</button>';
  }
  async function stopAnalysis(){
    stopRequested=true;
    showModelStatus('현재 요청이 끝나면 중지해. 완료한 결과는 유지돼.');
    if(jobKey)try{await input('/auto-analysis',JSON.stringify({job:jobKey,stop:true}))}catch(e){toast(e.message)}
  }
  function remaining(state,ms){
    const done=state.processed-(state.cached||0)-(state.failed||0)-(state.waiting||0);
    const left=state.total-state.processed;
    if(done<2||left<=0||ms<1000)return '';
    const minutes=Math.ceil(ms*left/done/60000);
    return ' · 이 단계 약 '+minutes+'분 남음';
  }
  async function runAnalysis(restore){
    if(running||window.teamView||!config?.autoAnalysis)return;
    running=true;stopRequested=false;issues.clear();lastProblem='';
    const report=[];
    try{
      for(const kind of ['commit_summary','team_code','session_summary','work_summary','person_summary','dialogue_summary']){
        const sessions=kind==='session_summary';
        const entries=kind==='commit_summary'?repos.commitJobs():kind==='person_summary'?mix.personJobs():kind==='dialogue_summary'?mix.dialogueJobs():kind==='team_code'?repos.codeJobs():sessions?mix.autoSessions():mix.autoWork();
        if(!entries.length){
          if(kind==='person_summary')mix.applyPeople([],[]);
          continue
        }
        phase=kind;
        const label=kind==='commit_summary'?'커밋 요약':kind==='person_summary'?'사람별 진행 상황':kind==='dialogue_summary'?'질문·답변 요약':kind==='team_code'?'저장소 코드 분석':sessions?'1단계 대화 요약':'2단계 업무 요약';
        const start=Date.now();
        showModelStatus((restore?'이전 분석 확인 중':'AI 요약 중')+' · '+label+' '+entries.length+'건');
        const payload={kind,restore,entries,areas:[],existing:[]};
        let state=await input('/auto-analysis',JSON.stringify(payload));
        jobKey=state.job;
        let shown=0;
        while(!state.done){
          if(kind==='dialogue_summary'&&state.results?.length>shown){
            for(const result of state.results.slice(shown))mix.applyDialogue(entries[result.index],result.answer);
            shown=state.results.length;
            if(active()&&!$('dialog').open&&!document.activeElement?.matches?.('input,textarea,select'))draw();
          }
          showModelStatus((stopRequested?'중지 중':restore?'저장 결과 확인':'AI 요약 중')+' · '+label+' '+state.processed+' / '+state.total+'건 ('+Math.floor(100*state.processed/Math.max(1,state.total))+'%)'+(restore||stopRequested?'':remaining(state,Date.now()-start))+(state.detail?' · '+state.detail:''));
          await new Promise(resolve=>setTimeout(resolve,650));
          state=await input('/auto-analysis',JSON.stringify({job:jobKey,stop:stopRequested}));
        }
        jobKey='';
        const plan=kind==='work_summary'?mix.workPlan():null;
        if(kind==='person_summary')mix.applyPeople(entries,state.results);
        else for(const result of state.results){
          const entry=entries[result.index];
          if(kind==='commit_summary')repos.applyCommit(entry,result.answer);
          else if(kind==='team_code')repos.applyCode(entry,result.answer);
          else if(sessions)mix.applySession(entry,result.answer);
          else if(kind==='dialogue_summary')mix.applyDialogue(entry,result.answer);
          else mix.applyWork(entry,result.answer,plan);
        }
        if(state.failed||state.waiting){
          const msg=state.failed?label+' 실패 · '+(state.error||'모델 연결을 확인해.'):'갱신 대기 중 · 전체 새로고침해.';
          issues.set(kind,msg);lastProblem=msg
        }
        if((kind==='commit_summary'||kind==='team_code'||kind==='person_summary')&&[0,3].includes(page)&&!$('dialog').open&&!document.activeElement?.matches?.('input,textarea,select'))render();
        report.push(label+' '+(state.results.length-state.cached)+'건 분석 · '+state.cached+'건 재사용'+
          (state.waiting?' · '+state.waiting+'건 갱신 대기':'')+(state.failed?' · '+state.failed+'건 실패 · '+state.error:''));
        if(state.stopped||stopRequested){report.push('중지됨');break}
        if(state.processed<state.total){report.push('남은 기록은 다음 전체 새로고침에서 재시도');break}
      }
      showModelStatus((!stopRequested&&report.length&&!report.some(s=>/실패|중지|재시도|대기/.test(s))?'완료 · ':'')+(report.join(' / ')||'분석 대상 없음'));
    }catch(e){lastProblem='분석 중단 · '+e.message;issues.set(phase,lastProblem);showModelStatus('자동 분석 중단 · '+e.message+' · 전체 새로고침으로 이어서 진행해.')}
    finally{
      running=false;jobKey='';showModelStatus(modelStatus);
      if([0,3,8].includes(page)||page>=11||page===2&&[1,2,6].includes(filter)){
        if(!$('dialog').open&&!document.activeElement?.matches?.('input,textarea,select'))render()
      }
    }
  }
  let syncing=false,summary='자동 연결 준비 중',initial=true;
  function syncStatus(text){
    summary=text;
    const node=$('#syncStatus');if(node)node.textContent=text;
  }
  let checkingLocal=false;
  async function refreshLocal(){
    if(typeof localDesk==='undefined')return 0;
    let count=await localDesk.refresh(true);
    if(config?.vault)count+=await mix.scan(config.vault,false,true);
    return count;
  }
  async function watchLocal(){
    if(window.teamView||running||syncing||checkingLocal)return;
    checkingLocal=true;
    try{
      const changes=await refreshLocal();
      if(!syncing&&changes&&config?.autoAnalysis&&config.localAnalysis&&!stopRequested)await runAnalysis(false);
    }finally{checkingLocal=false}
  }
  async function sync(full=false,manual=false,opening=false){
    if(window.teamView||syncing||running||!mix.needsSession)return;
    if(checkingLocal){if(manual)toast('메모와 문서를 확인 중이야. 잠시 후 다시 눌러.');return}
    syncing=true;
    let total=0,changed=0,local=0,failed=0,problem='',git=0;
    try{
      syncStatus('대화방과 저장소 확인 중…');
      if(manual||opening)local=await refreshLocal();
      for(const r of repos.data)mix.syncRepo(r);
      try{
        const all=await input('/desktop-sessions','');
        total=all.length;mix.indexSessions(all);
        if(desktop&&!busy&&!current){
          sessions=all.slice().sort((a,b)=>epoch(b.updated)-epoch(a.updated));
          error='';loaded=new Date().toLocaleTimeString('ko-KR');
        }
        for(const s of all){
          if(!mix.needsSession(s))continue;
          try{
            const rows=await input('/desktop-conversation',s.id);
            if(!rows.length){failed++;continue}
            mix.syncSession(s,rows);changed++;
            if(desktop&&!busy&&current?.id===s.id){
              current=s;messages=rows;
              if(!query)pos=Math.max(0,Math.ceil(rows.length/limit)-1);
            }
          }catch{failed++}
          if((changed+failed)%5===0)syncStatus('OpenCode '+total+'개 중 '+(changed+failed)+'개 처리 중…');
        }
      }catch(e){problem=e.message;if(desktop&&!current)error=e.message}
      if(full){
        try{git=await repos.poll(initial);initial=false}catch(e){problem+=(problem?' · ':'')+e.message}
      }
      const parts=['OpenCode '+total+'개 확인 · '+changed+'개 갱신','저장소 '+repos.data.length+'개'+(full?' · '+git+'개 갱신':'')];
      if(failed)parts.push('빈 대화 또는 읽기 실패 '+failed+'개');
      if(repos.errors.size)parts.push('GitHub 조회 실패 '+repos.errors.size+'개 · 설정에서 확인');
      if(problem)parts.push(problem);
      syncStatus(parts.join(' / ')+' · '+new Date().toLocaleTimeString('ko-KR'));
      const editing=document.activeElement?.matches?.('input,textarea,select,[contenteditable]')||$('dialog').open;
      if(!editing&&page!==7&&(manual||changed||git||full&&([0,3,7,8].includes(page)||page===2&&filter===2)))render();
      if(manual)toast((repos.feed().some(x=>x.fresh)?'GitHub 새 변경 · '+repos.feed().filter(x=>x.fresh).length+'곳 · 홈에서 확인':summary)+(updateIssue?' · 허브 업데이트 오류는 설정에서 확인':''))
    }catch(e){syncStatus('자동 연결 확인 필요 · '+e.message)}
    finally{syncing=false}
    if(config?.autoAnalysis&&(manual||!stopRequested&&(opening||changed||git||full&&(repos.commitJobs().length||repos.codeJobs().length)||local&&config.localAnalysis))){
      await runAnalysis(false)
    }
  }
  async function setup(){
    if(window.teamView){render();return}
    try{config=await input('/settings','');if(config?.repoSettings)await repos.restoreLinks(config.repoSettings)}catch(e){toast(e.message)}
    if(mix.needsSession&&typeof setInterval==='function'){
      sync(true,false,true);
      let tick=0;
      setInterval(()=>sync(++tick%5===0),120000);
      setInterval(watchLocal,60000);
    }
    if(!config)return;
    if(config.teamUntil)watchTeam();
    try{if(active()&&!current&&!busy&&!error&&sessions?.length===0)draw();if(page===7||page===0)render();
      if(config.autoUpdate){checkUpdate(false,true);setInterval(()=>checkUpdate(false,true),600000)}}catch(e){toast(e.message)}
  }
  function mountFooter(){
    const plain=window.teamView?window.location?.protocol==='http:':config?.team?.startsWith('http://');
    const footer=$('.navfoot');if(!footer)return;
    const label=plain?'HTTP 공유 · 로그인 없음':window.teamView?'팀 공유':config?.team?'팀 공유 중':'로컬 조회';
    if(!window.teamView&&offer?.next)footer.innerHTML='<small>'+esc(label)+'</small><button class="outline" onclick="reader.openUpdate()">새 버전 '+esc(offer.next)+' · 적용하기</button>';
    else footer.textContent=label;
  }
  function sourceTabs(){return tabs(['OpenCode','ChatGPT','Obsidian','내부 문서','Flow 분석','업무 기록'],1)}
  function mount() {
    mountFooter();
    if(page===2&&filter>=4){
      $('article').innerHTML='<h1>자료</h1>'+sourceTabs()+(filter===4?localDesk.documents():filter===5?localDesk.view():mix.view());return
    }
    if(page===2&&filter===2&&mix.gptActivity){
      $('article').innerHTML='<h1>자료</h1>'+sourceTabs()+mix.gptActivity();return
    }
    if(page===2&&filter&&(window.teamView||filter===2)){
      $('article').innerHTML='<h1>자료</h1>'+sourceTabs()+
        (filter===1?'<p class="soft">팀 화면에는 업무에 연결하고 저장한 대화만 보여. 전체 세션은 허브를 실행한 PC에서 run.bat이 연 로컬 주소로 확인해.</p>':'')+mix.sharedActivity(filter);return
    }
    if(page===2&&filter===3){
      $('article').innerHTML='<h1>자료</h1>'+sourceTabs()+mix.notesView();
      mix.noteList();return
    }


    if (!active()) return;
    $('article').innerHTML = '<h1>자료</h1><p class="lead">대화 요약과 연결된 자료를 확인해.</p>'+
      sourceTabs()+'<div id="oc"></div>';
    if (loaded) $('article .lead').textContent += ' 마지막 조회 '+loaded;
    if (sessions===null && !busy && !error) load();
    else show();
  }
  return {
    analyzeCode:()=>runAnalysis(false),includeLocal:()=>!!config?.localAnalysis,gptProject:()=>config?.gptProject??window.importProject??'',watchLocal,
    analysisHint,analysisPanel,stopAnalysis,remaining,input,setup,sync,updateIssue:()=>updateIssue,syncStatus:()=>summary,isSyncing:()=>syncing,checkUpdate,openUpdate,stopSharingForUpdate,install,panel,configure,team,protocol,probe,test,connect(){if(current&&!error&&!busy){mix.attachSession(current,messages);return runAnalysis(false)}},
    refresh(){
      if(window.teamView)return mix.reload();
      if(running)return toast('AI 요약 중 · 홈에서 진행 상황을 확인해.');
      checkUpdate();

      if(busy) return toast('세션을 읽고 있어.');
      if(syncing)return toast('자동 연결이 진행 중이야. 홈에서 진행 상황을 확인해.');
      if(desktop){current=null;titleFilter='';return sync(true,true)}
      load().then(()=>sync(true,true));
    },
    switchSource(){
      if(busy || window.teamView)return;
      desktop=!desktop;
      sessions=null;
      titleFilter='';
      return load();
    },
    async checkSessions(button){
      const status=$('#sessionStatus');
      button.disabled=true;
      status.textContent='OpenCode 세션 목록 확인 중…';
      try{
        const rows=await input('/sessions','');
        status.textContent=config.project+' · 세션 '+rows.length+'개. '+(rows.length?'자료에서 다시 읽기를 눌러.':'같은 폴더에서 opencode session list --format json 결과를 확인해.');
      }catch(e){status.textContent=e.message}
      finally{button.disabled=false}
    },
    clearSearch(){titleFilter='';show()},
    mount, open:i=>load(sessions[i]), reload:()=>load(current),
    back(){if (!busy){current=null;messages=[];error='';show()}},
    turn(n){pos+=n;draw();$('#oc').scrollIntoView()},
    context(i){query='';pos=Math.floor(i/limit);show();$('#msg'+i).scrollIntoView({block:'center'})}
  };
})();
// Start on the dashboard
tasks.splice(0,tasks.length);
go(0);
mix.restore().then(()=>reader.setup());

if(typeof setInterval==='function')setInterval(mix.checkUpdates,20000);
