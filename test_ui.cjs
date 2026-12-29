const fs=require('fs'),assert=require('assert'),vm=require('vm');
const el={},element=s=>el[s]??={innerHTML:'',close(){},style:{},addEventListener(){},classList:{remove(){}},scrollIntoView(){this.scrolled=true}};
const ctx={document:{querySelector:element,addEventListener(){}},scrollTo(){},fetch:async url=>({ok:true,json:async()=>url==='/sessions'?[{title:'테스트',id:'ses_01'}]:Array.from({length:1001},(_,i)=>({role:'user',text:'항목 '+i+'<img>'}))})};
ctx.window=ctx;vm.createContext(ctx);
vm.runInContext(fs.readFileSync('index.html','utf8').split('<script>')[1].split('</script>')[0],ctx);
ctx.clearTimeout=()=>{};ctx.setTimeout=()=>1;
const run=s=>vm.runInContext(s,ctx);
for(const i of [0,1,2,3,7,8,11,12]){
 run('go('+i+')');
 assert(el.article.innerHTML.length>70);
}
run('go(7)');assert(el.article.innerHTML.includes('2026-12-24.md'));
const plan=run('versionPlan');
const g={type:'ChatGPT',versions:[{path:'loader.py',modified_at:'2026-12-24T08:00:00+09:00'}]};
const o={type:'OpenCode',rows:[{edits:[{path:'loader.py',modified_at:'2026-12-24T09:00:00+09:00'}]},{text:'later question'}]};
assert.equal(plan([o,g])[0].current,null);
const ge=g.versions[0],oe=o.rows[0].edits[0];
ge.sha256='a'.repeat(64);oe.sha256='b'.repeat(64);oe.base_sha256=ge.sha256;
ge.modified_at='2026-12-24T13:00:00+09:00';
assert.equal(plan([o,g])[0].current.r.type,'OpenCode');
const branch={versions:[{path:'loader.py',sha256:'c'.repeat(64),base_sha256:ge.sha256}]};
assert.equal(plan([o,g,branch])[0].status,'분기 확인');
delete oe.base_sha256;
g.versions[0].modified_at=null;
assert.equal(plan([o,g])[0].current,null);
g.versions[0].sha256=o.rows[0].edits[0].sha256='c'.repeat(64);
assert.equal(plan([o,g])[0].status,'내용 동일');
g.versions[0].check='mismatch';assert.equal(plan([o,g])[0].current,null);
assert.equal(plan([{versions:[{path:'x/a.py'},{path:'y/a.py'}]}]).length,2);
const shape=run('flowShape')({pipelines:[{nodes:[{id:'a',name:'Source'},{id:'b',name:'Transformer',inputs:[{links:[{node_id_ref:'a'}]}]}]}],password:'secret'});
assert.equal(shape.nodes.length,2);assert.equal(shape.edges[0].join('→'),'a→b');assert(!shape.flat.has('password'));
const repo=run('repos');
assert(repo.link({repo:'test/repo',commit:'a'.repeat(40)}).includes('/commit/'));
assert(!repo.link({repo:'test/repo'}).includes('/commit/'));
assert(!repo.link({repo:'evil.com/?x'}));
assert(repo.link({repo:'user/repo',folder:'src'}).includes('/commits/main/src'));
(async()=>{
 const m=run('mix');
 m.create('테스트','DataStage');
 await m.addFile({name:'review.json',text:async()=>JSON.stringify({title:'DataStage',summary:'테스트',zip_checks:{'loader.py':'mismatch'},artifacts:g.versions})});
 m.attachSession({id:'ses_x',title:'loader.py'},[{role:'assistant',text:'<img>',edits:o.rows[0].edits}]);
 assert(el.article.innerHTML.includes('ZIP 대조 필요'));
 assert(!el.article.innerHTML.includes('<img>'));
 el.dialog.showModal=()=>{el.dialog.open=true};
 el.dialog.close=()=>{el.dialog.open=false};
 m.original(1);
 assert(el.dialog.innerHTML.includes('대화 요약 준비 중'));
 assert(!el.dialog.innerHTML.includes('&lt;img&gt;'));
 m.applyDialogue({id:'ses_x',updated:undefined},[{question:'수정 요청',answer:'수정한 파일 요약'}]);
 m.original(1);
 assert(el.dialog.innerHTML.includes('요청 요약'));
 assert(el.dialog.innerHTML.includes('OpenCode 답변 요약'));
 assert(el.dialog.innerHTML.includes('수정한 파일 요약'));
 assert(!el.dialog.innerHTML.includes('&lt;img&gt;'));
 m.original(0);
 assert(el.dialog.innerHTML.includes('ChatGPT 답변 요약'));
 run('closeBox()');
 let saved;
 ctx.reader={mount(){},panel(){return ""},input:async(path,body)=>{if(body)saved=JSON.parse(body).data;return {revision:'rev',data:saved}}};
 await m.restore();
 repo.data.push({repo:'owner/demo',branch:'main',area:'예시',who:'내 저장소',changes:[],files:new Map([['a','hash']]),commit:'a'.repeat(40)});
 m.git(0);
 assert(repo.cards('내 저장소').includes('전체 파일 · 1개'));
 assert(repo.fileList(0,'a').includes('<li>a</li>'));
 assert(!repo.fileList(0,'zzz').includes('<li>a</li>'));
 m.attach({type:'로컬',id:'doc',title:'doc',text:'문서'});
 m.attach({type:'Obsidian',id:'note',title:'note',text:'메모',part:{tasks:[]}});
 m.enable(true);await m.saveLocal();
 assert.equal(saved.groups[1].items.length,5);
 const other={...ctx,window:null};other.window=other;vm.createContext(other);
 vm.runInContext(fs.readFileSync('index.html','utf8').split('<script>')[1].split('</script>')[0],other);
 await vm.runInContext('mix.restore()',other);
 assert(vm.runInContext('mix.view()',other).includes('출처 5종'));
 assert.equal(vm.runInContext('repos.data[0].files.get("a")',other),'hash');
 const classify=run('classify');
 assert.equal(classify('SAP LIMS2 MDM').area,'');
 assert.equal(classify('SAP LIMS2 MDM').tags.join(','),'SAP,LIMS,MDM');
 assert.equal(classify('LIMS 페이징').area,'DataStage');
 assert.equal(classify('LIMS 코드그룹 판별').area,'공통코드');
 assert.equal(classify('공통코드 DataStage 페이징').area,'');
 assert(!el.aside.innerHTML.includes('예시 프로젝트'));
 run('go(11)');assert(el.article.innerHTML.includes('Flow 분석'));
 run('go(12)');assert(!el.article.innerHTML.includes('Flow 분석'));
 assert(el.article.innerHTML.includes('내부 문서'));
 ctx.reader.input=async()=>({skipped:[],notes:[{path:'2026-12-24.md',sections:[
 {line:1,title:'LIMS 페이징',text:'완료: 조회 테스트',tasks:[]},
 {line:3,title:'SAP 공통코드',text:'진행 중: 코드그룹 판별',tasks:[]},
 {line:5,title:'EAM',text:'회의',tasks:[]}]}]});
 await m.scan('demo');m.daily(0);m.daily(0);
 m.open(0);assert(!m.view().includes('파일별 기준 버전'));
 assert.equal(JSON.parse(m.modelInput()).records.length,0);
 run('go(0)');
 for(const t of ['진행 상황','조회 테스트','코드그룹 판별','관련 기록 보기'])assert(el.article.innerHTML.includes(t),t);
 assert(!el.aside.innerHTML.includes('프로젝트'));
 assert(!el.aside.innerHTML.includes('업무 질문'));
 assert.equal(run('typeof contextChat'),'undefined');
 assert.equal(run("summaryItems('+ 문제 원인으로 인해 처리 방식 변경').length"),1);
 assert.equal(run("displayText('C:/Users/USER/test.py')"),'test.py');
 console.log('UI tests OK')
})();

// Only trusted online releases may install automatically, with no unsaved edits.
(async()=>{
 let installs=0, shared=false, online=true, dirty=false,modalBody='';
 const nodes={},get=s=>nodes[s]??={open:false,innerHTML:''};
 const ui={document:{addEventListener(){}},$:get,mix:{unsaved:()=>dirty},
   localDesk:{pending:()=>false},modal(title,body){modalBody=body},toast(){},esc:String,page:8,
   fetch:async(path,options)=>({ok:true,json:async()=>{
     if(path==='/settings')return {autoUpdate:true};
     if(options.body){installs++;return {backup:'ok'}}
     return {build:1,next:2,modified:[],changed:[],online,sharing:shared,stamp:'test'}
   }}),setInterval(){}};
 ui.window=ui;vm.createContext(ui);
 vm.runInContext(fs.readFileSync('reader.js','utf8').split('// Start on the dashboard')[0],ui);
 await ui.reader.setup();
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(installs,1);
 shared=true;dirty=true;await ui.reader.checkUpdate(false,true);
 assert(get('.navfoot').innerHTML.includes('적용하기'));
 assert(ui.reader.panel().includes('새 버전 2'));
 assert(ui.reader.panel().includes('reader.openUpdate()'));
 ui.reader.openUpdate();assert(modalBody.includes('같은 주소에서 자동으로 다시 열려'));

 shared=false;dirty=true;await ui.reader.checkUpdate(false,true);
 assert(get('#updateOffer').innerHTML.includes('다운로드 및 검증 완료'));
 ui.reader.openUpdate();assert(modalBody.includes('적용하기 · 백업 후 재시작'));

 dirty=false;online=false;await ui.reader.checkUpdate(false,true);
 online=true;shared=true;await ui.reader.checkUpdate(false,true);
 assert.equal(installs,2);
 ui.teamView=true;await ui.reader.checkUpdate(false,true);
 assert.equal(installs,2);
 console.log('Auto update guards OK');
})();

// An empty CLI result, a filtered list and a team view need different guidance.
(async()=>{
 const nodes={}, get=s=>nodes[s]??={innerHTML:''};
 let rows=[];
 const ui={document:{addEventListener(){}},$:get, page:2, filter:1, esc:run('esc'),displayText:run('displayText'),list:run('list'),icon:()=>'',tabs:()=>'',categoryOf:()=>'',epoch:run('epoch'),
   mix:{sharedActivity:()=>''},fetch:async path=>({ok:true,json:async()=>path==='/settings'?{project:'C:/work'}:rows})};
 ui.window=ui;vm.createContext(ui);
 vm.runInContext(fs.readFileSync('reader.js','utf8').split('// Start on the dashboard')[0],ui);
 ui.render=ui.reader.mount;
 await ui.reader.setup();
 await ui.reader.reload();
 assert(!get('#matches').innerHTML.includes('C:/work'));
 rows=[{title:'first',updated:1},{title:'second',updated:2}];
 await ui.reader.checkSessions({});
 assert(get('#sessionStatus').textContent.includes('세션 2개'));
 await ui.reader.reload();
 const listHtml=get('#matches').innerHTML;
 assert(listHtml.indexOf('second')>=0 && listHtml.indexOf('second')<listHtml.indexOf('first'));
 get('#ocSearch').value='missing';get('#ocSearch').oninput();
 assert(get('#matches').innerHTML.includes('검색 초기화'));
 ui.reader.clearSearch();
 assert(get('#matches').innerHTML.includes('second'));
 rows=[{id:'ses_b',title:'room',directory:'C:/test<dir>'}];
 await ui.reader.switchSource();
 assert(!get('#matches').innerHTML.includes('C:/test'));
 assert(get('#matches').innerHTML.includes('room'));
 assert(get('#oc').innerHTML.includes('작업 폴더로 돌아가기'));
 ui.teamView=true;ui.reader.mount();
 assert(get('article').innerHTML.includes('저장한 대화'));
 assert(!get('article').innerHTML.includes('C:/work'));
 console.log('OpenCode session checks OK');
})();

// Real host flow with a simulated local DB and a public repository.
(async()=>{
 const nodes={},get=s=>nodes[s]??={innerHTML:'',style:{},addEventListener(){},classList:{remove(){}},scrollIntoView(){}};
 let saved,reads=0,version=1;
 const sessions=Array.from({length:47},(_,i)=>({title:i?'모호한 요청':'페이징',id:'ses_'+i,directory:i?'/x':'/paging',updated:1}));
 const ui={document:{querySelector:get,addEventListener(){}},scrollTo(){},setTimeout(){},clearTimeout(){},fetch:async(url,opts)=>({ok:true,json:async()=>{
   if(url==='/state'){if(opts.body)saved=JSON.parse(opts.body).data;return {revision:'rev',data:saved}}
   if(url==='/desktop-sessions')return sessions;
   if(url==='/desktop-conversation'){reads++;return [{role:'user',text:'질문'},{role:'assistant',text:'답변'+version}]}
   if(url==='/public-repos')return opts.body?{files:{'paging.py':'hash'+version},commit:String(version).repeat(40),committedAt:Date.parse('2026-12-29T01:05:00Z'),subject:'Paging <fix>'}:['owner/paging@main'];
   throw Error('unexpected '+url);
 }})};
 ui.window=ui;vm.createContext(ui);
 const ev=s=>vm.runInContext(s,ui);
 ev(fs.readFileSync('index.html','utf8').split('<script>')[1].split('</script>')[0]);
 ev(fs.readFileSync('reader.js','utf8').split('// Start on the dashboard')[0]);
 const m=ev('mix'),r=ev('repos');
 await m.restore();
 r.data.push({repo:'owner/paging',branch:'main',area:'DataStage',who:'팀 저장소',changes:[]});
 await ui.reader.sync(true);await m.saveLocal();
 assert.equal(reads,47);
 const flat=()=>saved.groups.flatMap(g=>g.items);
 assert.equal(flat().length,48);
 ev('go(0)');
 assert(get('article').innerHTML.includes('업무 현황'));
 assert(!get('article').innerHTML.includes('예시'));
 assert(get('aside').innerHTML.includes('자료 추가'));
 assert(!get('aside').innerHTML.includes('통합 맥락'));
 ev('go(3)');
 assert(get('article').innerHTML.includes('owner/paging'));
 assert(!get('article').innerHTML.includes('repos.form'));
 assert(get('article').innerHTML.includes('최근 업무 요약'));
 assert(!get('article').innerHTML.includes('mix.original('));
 assert(!get('article').innerHTML.includes('모호한 요청'));
 assert(get('article').innerHTML.includes('AI 요약이 준비되면'));
 get('dialog').showModal=()=>{};
 for(const kind of ['gpt','git','flow']){
   ev("addMaterial('"+kind+"')");
   assert.equal(get('dialog').innerHTML.split('type="file"').length,2);
 }
 ev('go(8)');
 assert(!get('article').innerHTML.includes('type="file"'));
 assert.equal(saved.groups[0].items.length,0);
 assert.equal(saved.groups.find(g=>g.name==='페이징').items.length,1);
 await ui.reader.sync(true);
 assert.equal(reads,47);
 sessions[0].updated=2;version=2;
 sessions.push({title:'공통코드 판별',id:'ses_new',updated:2});
 await ui.reader.sync(true);await m.saveLocal();
 assert.equal(reads,49);assert.equal(flat().length,49);
 assert.equal(flat().find(r=>r.id==='ses_0').rows[1].text,'답변2');
 assert(flat().find(r=>r.type==='Git').text.includes('수정 · paging.py'));
 assert.equal(flat().find(r=>r.id==='ses_0').refIndex,0);
 assert.equal(r.data[0].history.length,1);
 ev('go(0)');
 for(const word of ['새 변경','10:05 KST','Paging &lt;fix&gt;','paging.py','읽음 처리'])assert(get('article').innerHTML.includes(word),word);
 r.markRead(0);
 assert(!get('article').innerHTML.includes('onclick="go(3)">새 변경'));
 assert(r.updatesPanel(false).includes('Paging &lt;fix&gt;'));

 r.data[0].person='팀원';
 ev("manualWork.push({who:'팀원',title:'입력 검증',detail:'빈 값 처리',active:true,time:1});go(0)");
 assert(get('article').innerHTML.includes('팀원'));assert(get('article').innerHTML.includes('빈 값 처리'));
 ev('finishWork(0)');await m.saveLocal();assert.equal(saved.manualWork[0].active,false);
 m.open(saved.groups.findIndex(g=>g.items.some(x=>x.id==='ses_0')));m.remove(0);await ui.reader.sync(true);await m.saveLocal();
 assert.equal(flat().length,48);
 assert.equal(reads,49);
 console.log('Context sync OK');
})();

(async()=>{
 const nodes={}, get=s=>nodes[s]??={open:false};
 let online=false;
 const ui={document:{addEventListener(){}},$:get,toast(){},mix:{},page:8,
   fetch:async()=>({ok:true,json:async()=>({build:1,connected:online,diagnostic:online?'':'HTTP 407'})})};
 ui.window=ui;vm.createContext(ui);
 vm.runInContext(fs.readFileSync('reader.js','utf8').split('// Start on the dashboard')[0],ui);
 await ui.reader.checkUpdate();
 assert(get('#updateIssue').textContent.includes('허브 업데이트 확인 실패'));
 assert(get('#updateStatus').textContent.includes('HTTP 407'));
 online=true;await ui.reader.checkUpdate(true);
 assert.equal(get('#updateIssue').textContent,'');
 console.log('Update status OK');
})();

// Timed sync analyzes changes, while unchanged inputs reuse summaries.
(async()=>{
 const nodes={},get=s=>nodes[s]??={innerHTML:'',style:{},addEventListener(){},classList:{remove(){}}};
 let requests=[],tick,version=1,memo='original',docTime=1;
 const ui={document:{querySelector:get,addEventListener(){}},scrollTo(){},setTimeout(){},clearTimeout(){},
   setInterval(f,ms){if(ms===120000)tick=f},
   fetch:async(url,opts)=>({ok:true,json:async()=>{
     if(url==='/settings')return {autoAnalysis:true,firstAnalysis:true,gptProject:'Example',vault:'vault',localAnalysis:true};
     if(url==='/local')return {files:[{path:'doc',size:3,time:docTime}],model:{}};
     if(url==='/notes')return {notes:[{path:'day.md',sections:[{line:1,title:'공통코드 판별',text:memo,tasks:[]}]}],skipped:[]};
     if(url==='/desktop-sessions')return [{id:'ses_test',title:'페이징',updated:version}];
     if(url==='/desktop-conversation')return [{role:'user',text:'테스트'}];
     if(url==='/public-repos')return [];
     if(url==='/auto-analysis'){
       const p=JSON.parse(opts.body);
       if(p.kind==='dialogue_summary')return {done:true,job:'dialogue',processed:p.entries.length,total:p.entries.length,cached:0,
         results:p.entries.map((e,index)=>({index,answer:[{question:'요청 요약',answer:'답변 요약'}]}))};
       if(p.kind==='person_summary')return {done:true,job:'people',processed:p.entries.length,total:p.entries.length,cached:0,
         results:p.entries.map((e,index)=>({index,answer:e.name+'의 진행 요약'}))};
       requests.push(p);
       if(p.kind==='team_code')return {done:true,job:'code',processed:1,total:1,cached:0,results:[{index:0,
        answer:{count:1,mode:'최초',part:'데이터 입력',completed:'기존 중복 검사 확인',in_progress:'빈 값 처리 TODO',time:12345}}]};
       return {done:true,job:'abc',processed:1,total:1,cached:0,results:[{index:0,answer:p.kind==='session_summary'?
        {area:'공통코드',topic:'판별',goal:'분석',confident:true,result:'확인'}:JSON.stringify({part:'원천 조회',goal:'처리 개선',problem:'시간 초과',completed:'종합 결과',in_progress:'조회 성능 테스트',pending:'다음 단계'})}]};
     }
     throw Error('unexpected '+url);
   }})};
 ui.window=ui;vm.createContext(ui);
 const ev=s=>vm.runInContext(s,ui);
 ev(fs.readFileSync('index.html','utf8').split('<script>')[1].split('</script>')[0]);
 ev(fs.readFileSync('reader.js','utf8').split('// Start on the dashboard')[0]);
 const m=ev('mix');
 await ui.reader.setup();await new Promise(r=>setImmediate(r));
 assert.equal(requests.length,2);
 assert.equal(requests[0].restore,false);
 assert.equal(requests[1].entries[0].name,'페이징');
 assert(requests[1].entries[0].content.join('').includes('확인'));
 m.open(1);assert(m.view().includes('종합 결과'));
 assert(!m.view().includes('사내 모델 종합 준비'));
 assert(m.view().includes('관련 대화와 자료'));
 assert.equal(ui.reader.remaining({processed:3,total:10,cached:2},60000),'');
 assert(ui.reader.remaining({processed:4,total:10,cached:2},60000).includes('3분'));
 assert(ui.reader.analysisPanel().includes('완료'));
 ev('go(2,6)');assert(get('article').innerHTML.includes('완료 · 1단계 대화 요약'));ev('go(0)');assert.equal(typeof ui.reader.stopAnalysis,'function');
 await tick();assert.equal(requests.length,2);
 for(const t of ['원천 조회','조회 성능 테스트','종합 결과','시간 초과'])assert(get('article').innerHTML.includes(t),t);
 assert(!get('article').innerHTML.includes('다음 단계'));
 await ui.reader.sync(true,true);
 assert.equal(requests[3].entries[0].name,'페이징');
 version++;await tick();assert.equal(requests.length,6);
 await tick();assert.equal(requests.length,6);
 m.open(1);
 const file={name:'test.json',text:async()=>JSON.stringify({tasks:[
  {chatgpt_project:'Example',task_id:'1',title:'Included',request:'message'},
  {chatgpt_project:'Example2',title:'Forbidden',request:'other'},
  {title:'Unknown',request:'other'}]})};
 await m.addFile(file);await m.addFile(file);
 assert(m.gptActivity().includes('Included'));assert(m.gptActivity().includes('1건'));
 assert(!m.gptActivity().includes('Forbidden'));assert(!m.gptActivity().includes('Unknown'));
 m.daily(0);m.open(1);ev('localDesk.attachDoc(0)');
 memo='changed memo';docTime=120000;
 await ui.reader.watchLocal();
 assert(JSON.stringify(m.autoWork()).includes('changed memo'));
 assert.equal(requests.length,8);await ui.reader.watchLocal();assert.equal(requests.length,8);
 ui.reader.includeLocal=()=>false;
 assert(!JSON.stringify(m.autoWork()).includes('changed memo'));
 const repos=ev('repos'),repo={repo:'owner/test',who:'팀 저장소',branch:'main',person:'김담당'};
 repos.data.push(repo);
 const snap={files:{'a.py':'hash'},team:{'':'t1'},commit:'f'.repeat(40)};
 repos.applySnapshot(repo,snap,'test.zip');
 await ui.reader.analyzeCode();
 assert.equal(requests[8].kind,'team_code');
 assert.equal(requests[8].entries[0].token,'t1');
 ev('go(0)');
 const member=m.personJobs().find(e=>e.name==='김담당');
 assert.deepEqual(Array.from(member.sources),['GitHub']);
 assert(!member.content.join('').includes('실행 오류'));
 assert(!member.content.join('').includes('시간 초과'));
 for(const t of ['김담당의 진행 요약','추정 · 데이터 입력','기존 중복 검사 확인','빈 값 처리 TODO','commit/'+snap.commit])assert(get('article').innerHTML.includes(t),t);
 repos.applySnapshot(repo,snap,'test.zip');
 assert.equal(repos.codeJobs().length,0);
 repos.applySnapshot(repo,{...snap,files:{'a.py':'hash2'},team:{'':'t2'}},'second.zip');
 repos.applyCode(requests[8].entries[0],{completed:'오래된 분석',time:12346});
 assert.equal(repos.codeJobs().length,1);
 repos.applyCode(repos.codeJobs()[0],{count:1,mode:'변경',part:'데이터 입력',completed:'빈 값 검사 추가',in_progress:'',time:12347});
 ev('go(0)');
 assert(get('article').innerHTML.includes('빈 값 검사 추가'));
 assert(!get('article').innerHTML.includes('빈 값 처리 TODO'));
 assert(!get('article').innerHTML.includes('오래된 분석'));
 m.open(0);
 const bundle={name:'Example-context.json',text:async()=>JSON.stringify({chatgpt_project:'Example',tasks:Array.from({length:14},(_,i)=>({task_id:'task'+i,title:'검토 '+i,request:'질문',summary:'검토 요약 '+i}))})};
 await m.addFile(bundle,true);await m.addFile(bundle,true);
 assert(get('article').innerHTML.includes('검토 요약 13'));
 assert(m.gptHome().includes('15건'));
 ev('go(0)');assert(!get('article').innerHTML.includes('ChatGPT 작업 기록 · 15건'));
 ev('go(2,2)');assert(get('article').innerHTML.includes('ChatGPT 작업 기록 · 15건'));
 console.log('Project filter, team code and incremental sync OK');
})();

// HTTP is explicit. Preview the scope before starting, without sending TLS paths.
(async()=>{
 let ok=false,started=0;
 const requests=[];
 const ui={page:7,document:{addEventListener(){}},$:()=>({}),mix:{},render(){},esc:String,
   clearTimeout(){},toast(s){throw Error(s)},modal(){},confirm(msg){assert(msg.includes('10.1.2.0/24'));return ok},
   FormData:class{constructor(form){return Object.entries(form.values)}},
   fetch:async(url,opts)=>({ok:true,json:async()=>{
     if(url==='/settings')return {};
     assert.equal(url,'/team');
     const v=JSON.parse(opts.body);
     requests.push(v);
     if(!v.preview){assert.equal(v.acknowledge,true);started++}
     return {team:'http://10.1.2.3:8443',scope:'10.1.2.0/24',until:0}
   }})};
 ui.window=ui;vm.createContext(ui);
 vm.runInContext(fs.readFileSync('reader.js','utf8').split('// Start on the dashboard')[0],ui);
 await ui.reader.setup();
 assert(ui.reader.panel().includes('HTTP · 로그인 없이 바로 접속'));
 const cert={},http={},form={elements:{protocol:{value:'http'}},querySelector:s=>s==='[data-cert]'?cert:http,
  values:{protocol:'http',ip:'10.1.2.3',port:'8443',minutes:'0',key:'do-not-send',cert:'do-not-send'}};
 ui.reader.protocol(form);
 assert(cert.hidden&&!http.hidden);
 await ui.reader.team(form);assert.equal(started,0);
 ok=true;await ui.reader.team(form);assert.equal(started,1);
 assert(!JSON.stringify(requests).includes('do-not-send'));
 assert(ui.reader.panel().includes('암호화 없이 공유 중'));
 console.log('HTTP sharing UI OK');
})();

// Own code + existing separate conversations and a linked note, through the actual refresh path.
(async()=>{
 const nodes={},get=s=>nodes[s]??={innerHTML:'',style:{},addEventListener(){},classList:{remove(){}}};
 let entries=[],cycles=0;
 const ui={document:{querySelector:get,addEventListener(){}},scrollTo(){},setTimeout(){},clearTimeout(){},
   fetch:async(url,opts)=>({ok:true,json:async()=>{
     if(url==='/settings')return {autoAnalysis:true,gptProject:'Example',localAnalysis:true};
     if(url==='/notes')return {skipped:[],notes:[{path:'day.md',sections:[{line:1,title:'회의',text:'src/read.sql 기준 확정',tasks:[]}]}]};
     if(url==='/desktop-sessions')return [{id:'ses_work',title:'실행 확인',directory:'C:/work/mine',updated:1}];
     if(url==='/desktop-conversation')return [{role:'assistant',text:'실행',edits:[{path:'src/read.sql'}]}];
     if(url==='/public-repos'){
       if(!opts.body)return ['owner/mine@main'];
       assert.deepEqual(JSON.parse(opts.body).teamFolders,['']);
       return {files:{'src/read.sql':'hash'+cycles},commit:'a'.repeat(40),team:{'':'token'+cycles}};
     }
     if(url==='/auto-analysis'){
       const p=JSON.parse(opts.body);
       if(p.kind==='dialogue_summary')return {done:true,job:'dialogue',processed:p.entries.length,total:p.entries.length,cached:0,
         results:p.entries.map((e,index)=>({index,answer:[{question:'요청 요약',answer:'답변 요약'}]}))};
       if(p.kind==='person_summary'){
         assert.equal(p.entries.length,1);
         for(const t of ['GitHub','ChatGPT','OpenCode','Obsidian'])assert(p.entries[0].sources.includes(t),t);
         return {done:true,job:'people',processed:1,total:1,cached:0,results:[{index:0,answer:'조회 조건을 변경했고 오류를 재현 중이야.'}]};
       }
       if(p.kind==='work_summary')entries=p.entries;
       return {done:true,job:'abc',processed:p.entries.length,total:p.entries.length,cached:0,results:p.entries.map((e,index)=>({index,
        answer:p.kind==='team_code'?{part:'원천',completed:'조건 변경'+cycles,paths:['src/read.sql'],count:1,time:1000+cycles,mode:cycles?'변경':'최초'}:
        p.kind==='session_summary'?{goal:'테스트',result:'실행 오류'}:JSON.stringify({part:'조회',completed:'통합 결과',in_progress:'오류 재현'})}))};
     }
     throw Error(url)
   }})};
 ui.window=ui;vm.createContext(ui);
 const ev=s=>vm.runInContext(s,ui);
 ev(fs.readFileSync('index.html','utf8').split('<script>')[1].split('</script>')[0]);
 ev(fs.readFileSync('reader.js','utf8').split('// Start on the dashboard')[0]);
 const m=ev('mix'),repos=ev('repos');
 await ui.reader.setup();
 const mine={repo:'owner/mine',who:'내 저장소',branch:'main',folder:''};
 repos.data.push(mine);
 await m.scan('demo');m.daily(0);m.open(0);
 await m.addFile({name:'review.json',text:async()=>JSON.stringify({title:'설계',chatgpt_project:'Example',repository:'owner/mine',request:'설계안',artifacts:['src/read.sql']})});
 await ui.reader.sync(true,true);
 assert.equal(entries.length,1);
 const input=entries[0].content.join('');
 for(const term of ['조건 변경0','실행 오류','설계안','기준 확정','GitHub 코드 분석'])assert(input.includes(term),term);
 ev('go(0)');
 assert.equal(get('article').innerHTML.split('통합 결과').length,2);
 assert(get('article').innerHTML.includes('<li>조회 조건을 변경했고 오류를 재현 중이야.</li>'));
 assert(!get('article').innerHTML.includes('지금까지 한 일'));
 assert(get('article').innerHTML.includes('commit/'+'a'.repeat(40)));
 ev('go(3)');
 assert(get('article').innerHTML.includes('최근 업무 요약'));
 assert(get('article').innerHTML.includes('<li>조회 조건을 변경했고 오류를 재현 중이야.</li>'));
 assert(!get('article').innerHTML.includes('mix.original('));
 assert(!get('article').innerHTML.includes('실행 확인'));
 assert(!get('article').innerHTML.includes('설계안'));

 cycles=1;
 await ui.reader.sync(true,true);
 assert(entries[0].content.join('').includes('조건 변경1'));
 assert(!entries[0].content.join('').includes('조건 변경0'));
 ui.reader.includeLocal=()=>false;
 assert(!JSON.stringify(m.autoWork()).includes('기준 확정'));
 ui.reader.includeLocal=()=>true;
 repos.data.push({who:'팀 저장소',repo:'owner/other',branch:'main',files:new Map([['src/read.sql','abc']]),codeCurrent:true,
   codeLog:[{part:'외부',completed:'다른 팀의 코드',time:77}]});
 assert(!JSON.stringify(m.autoWork()).includes('다른 팀의 코드'));
 assert(!m.autoWork().some(e=>e.content.join('').includes('기준 확정')&&e.content.join('').includes('조건 변경1')));
 console.log('Own code with OpenCode, ChatGPT and Obsidian OK');
})();

// Daily notes are imported without a click, then tracked by section rather than line.
(async()=>{
 const nodes={},get=s=>nodes[s]??={innerHTML:'',style:{},addEventListener(){},classList:{remove(){}}};
 const section=(title,text,line=1)=>({title,text,line,tasks:[]});
 const day=(date,...sections)=>({path:'daily/'+date+'.md',date,sections,images:[]});
 const notes=[day('2026-12-24',section('조회','첫 조회')),day(null,section('임의','연결하지 않은 내용'))];
 const calls=[];
 let tick,saved={group:0,repos:[],groups:[{name:'미분류',items:[]},{name:'조회',items:[
  {id:'daily/2026-12-24.md#1',type:'Obsidian',date:'2026-12-24',title:'daily/2026-12-24.md · 조회',text:'첫 조회',part:section('조회','첫 조회')}
 ]}]};
 const ui={document:{querySelector:get,addEventListener(){}},scrollTo(){},setTimeout(){},clearTimeout(){},
  setInterval(f,ms){if(ms===60000)tick=f},
  fetch:async(url,opts)=>({ok:true,json:async()=>{
   if(url==='/state'){if(opts.body)saved=JSON.parse(opts.body).data;return {revision:'rev',data:saved}}
   if(url==='/settings')return {autoAnalysis:true,localAnalysis:true,vault:'vault'};
   if(url==='/notes')return JSON.parse(JSON.stringify({notes,skipped:[]}));
   if(url==='/desktop-sessions'||url==='/public-repos')return [];
   if(url==='/local')return {files:[],model:{}};
   if(url==='/auto-analysis'){
    const p=JSON.parse(opts.body);if(p.kind!=='person_summary')calls.push(p);
    return {done:true,job:'daily',total:p.entries.length,processed:p.entries.length,cached:0,
      results:p.entries.map((e,index)=>({index,answer:JSON.stringify({part:e.name,completed:'분석 완료'})}))};
   }
   throw Error(url)
  }})};
 ui.window=ui;vm.createContext(ui);
 const ev=s=>vm.runInContext(s,ui);
 ev(fs.readFileSync('index.html','utf8').split('<script>')[1].split('</script>')[0]);
 ev(fs.readFileSync('reader.js','utf8').split('// Start on the dashboard')[0]);
 const m=ev('mix');
 await m.restore();await ui.reader.setup();await new Promise(r=>setImmediate(r));
 assert.equal(calls.length,1);assert(!JSON.stringify(calls).includes('연결하지 않은 내용'));
 await tick();assert.equal(calls.length,1);
 notes.unshift(day('2026-12-25',section('미분류','새 메모')));
 await tick();assert.equal(calls.length,2);
 assert(calls[1].entries.some(e=>e.name.includes('2026-12-25')&&e.content.join('').includes('새 메모')));
 notes[0].sections=[section('미분류','새 메모 수정'),section('조회','다음 조회',4),section('조회','추가 조회',6)];
 await tick();assert.equal(calls.length,3);
 notes[0].sections[1].line=5;notes[0].sections[2].line=7;
 await tick();assert.equal(calls.length,3);
 await m.saveLocal();
 const records=()=>saved.groups.flatMap(g=>g.items);
 assert.equal(records().length,4);
 assert.equal(new Set(records().map(r=>r.id)).size,4);
 assert.equal(records().filter(r=>r.text==='첫 조회').length,1);
 assert(records().some(r=>r.text==='새 메모 수정'));
 m.open(saved.groups.findIndex(g=>g.name.includes('2026-12-25')));m.remove(0);
 await tick();await m.saveLocal();
 assert.equal(records().length,3);
 notes[0].sections.pop();await tick();await m.saveLocal();
 assert.equal(records().length,2);
 ui.reader.includeLocal=()=>false;
 assert.equal(m.autoWork().length,0);
 console.log('Obsidian daily auto-import, edits, repeated headings and exclusions OK');
})();

// The most recent commit wins even if the host scanned another repository later.
(async()=>{
 const nodes={},get=s=>nodes[s]??={innerHTML:'',style:{},addEventListener(){},classList:{remove(){}}};
 const kinds=[];
 let enabled=true;
 const ui={document:{querySelector:get,addEventListener(){}},scrollTo(){},setTimeout(){},clearTimeout(){},
   fetch:async(url,opts)=>({ok:true,json:async()=>{
     if(url==='/settings')return {autoAnalysis:enabled};
     if(url==='/desktop-sessions')return [];
     if(url==='/local')return {files:[],model:{}};
     if(url==='/public-repos'){
       if(!opts.body)return ['owner/recent@main','owner/old@main'];
       const recent=JSON.parse(opts.body).repo==='owner/recent';
       return {files:{'run.sql':'v2'},commit:(recent?'a':'b').repeat(40),subject:recent?'Recent':'Old',
         committedAt:Date.parse(recent?'2026-12-29T08:00:00Z':'2026-12-28T08:00:00Z')};
     }
     if(url==='/auto-analysis'){
       const p=JSON.parse(opts.body);kinds.push(p.kind);
       return {done:true,job:'test',processed:p.entries.length,total:p.entries.length,cached:0,results:p.entries.map((e,index)=>({index,
         answer:p.kind==='commit_summary'?{text:e.repo+'의 커밋 내용',basis:'코드 변경 일부'}:'상태 확인 결과'}))};
     }
     throw Error(url)
   }})};
 ui.window=ui;vm.createContext(ui);
 const ev=s=>vm.runInContext(s,ui);
 ev(fs.readFileSync('index.html','utf8').split('<script>')[1].split('</script>')[0]);
 ev(fs.readFileSync('reader.js','utf8').split('// Start on the dashboard')[0]);
 const r=ev('repos');
 for(const name of ['recent','old'])r.data.push({repo:'owner/'+name,branch:'main',who:'팀 저장소',person:name,files:new Map([['run.sql','v1']])});
 await ui.reader.setup();await ui.reader.sync(true,true);
 assert.equal(kinds[0],'commit_summary');
 assert.equal(kinds.at(-1),'person_summary');
 assert.equal(r.commitJobs().length,0);
 r.data[1].history[0].time=Date.now()+60000;
 r.markRead(0);
 assert.equal(r.feed()[0].r.repo,'owner/recent');
 const html=r.updatesPanel(false);
 assert(html.indexOf('owner/recent의 커밋 내용')<html.indexOf('owner/old의 커밋 내용'));
 assert(html.includes('<b>커밋 AI 요약</b><ul class="summary-bullets">'));
 const short=ev("compactCommit('Paging 조건 수정')");
 assert.equal(short.short,'Paging 조건 수정');
 assert.equal(short.full,'');
 assert.equal(ev("summaryBullets('- 조회 조건 변경\\n- 500행 단위 처리')"),'<ul class="summary-bullets"><li>조회 조건 변경</li><li>500행 단위 처리</li></ul>');
 assert.equal(ev("summaryBullets('조회 조건을 변경했어. 오류를 재현 중이야.')"),'<ul class="summary-bullets"><li>조회 조건을 변경했어.</li><li>오류를 재현 중이야.</li></ul>');
 assert.equal(ev("summaryBullets('- GLM 5.3 연결 확인 - 결과 검증')"),'<ul class="summary-bullets"><li>GLM 5.3 연결 확인</li><li>결과 검증</li></ul>');
 assert(ev("summaryBullets('- <script>')").includes('&lt;script&gt;'));
 const long='조회 조건 개선 및 오류 처리 보완 '.repeat(15);
 r.data[1].commitBriefs[0].text=long;
 const home=r.updatesPanel(true);
 assert(home.includes('변경 상세'));
 assert(!home.includes('…'));
 assert(home.includes(long.trim()));
 assert(ev('peopleBoard()').includes('관련 기록 보기'));
 ev('go(0)');
 const homePage=get('article').innerHTML;
 assert.equal(homePage.split('class="panel people-feed"').length,2);
 assert(!homePage.includes('class="person-main"'));
 assert(!homePage.includes('class="gitnews"'));
 assert(!homePage.includes('class="gptshortcut"'));
 assert(!homePage.includes('자료 연결 및 분석 상태'));
 assert(homePage.includes('class="person-records"'));
 assert(homePage.includes('onclick="go(1)"'));
 assert(homePage.includes('업무 저장'));
 assert.equal(ev('briefItem('+JSON.stringify(long)+')'),long.trim());
 const sentence='DataStage 데이터 적재 과정에서 서로 다른 데이터 타입으로 인해 발생한 변환 오류를 해결하기 위해 컬럼 매핑 규칙과 유효성 검사 방식을 수정함';
 assert(sentence.length>55);
 ev('personReports=[{name:hostLabel(),text:'+JSON.stringify('+ '+sentence+' (테스트 기준 정리)\n+ 두번째 항목은 상세에서만 표시\n+ 세번째 항목은 상세에서만 표시')+',sources:["OpenCode"]}]');
 const board=ev('peopleBoard()');
 assert(board.includes(sentence));
 const overview=board.split('class="home-brief">').map(x=>x.split('</div>')[0]).join('');
 assert(overview.includes(sentence));
 assert(!overview.includes('두번째 항목은 상세에서만 표시'));
 assert(!overview.includes('세번째 항목은 상세에서만 표시'));
 assert(board.includes('두번째 항목은 상세에서만 표시'));
 assert(board.includes('세번째 항목은 상세에서만 표시'));
 assert(!board.includes('class="gitnews"'));
 assert(board.includes('<span class="brief-explain">(테스트 기준 정리)</span>'));
 assert(!board.includes('…'));
 assert(ev('updatesWorkPanel()').includes(sentence));

 assert(!home.includes('<b>커밋 AI 요약</b>'));
 enabled=false;await ui.reader.setup();
 assert(ui.reader.analysisHint('person_summary').includes('자동 분석을 켜고'));
 console.log('Commit ordering, summaries and setup guidance OK');
})();

// Repository settings must survive a new tab with no saved work bundle.
(async()=>{
 let stored={revision:'0',items:null};
 function newTab(){
   const nodes={},get=s=>nodes[s]??={innerHTML:'',style:{},classList:{remove(){}},close(){},addEventListener(){}};
   const ui={document:{querySelector:get,addEventListener(){}},FormData:class{constructor(form){return Object.entries(form)}},scrollTo(){},setTimeout(){},clearTimeout(){}};
   ui.window=ui;vm.createContext(ui);
   const ev=s=>vm.runInContext(s,ui);
   ev(fs.readFileSync('index.html','utf8').split('<script>')[1].split('</script>')[0]);
   ui.reader={mount(){},input:async(path,raw)=>{
     assert.equal(path,'/repo-settings');
     const payload=JSON.parse(raw);
     assert.equal(payload.revision,stored.revision);
     stored={items:payload.items,revision:String(+stored.revision+1)};
     return stored
   }};
   return ev('repos')
 }
 const first=newTab();
 await first.restoreLinks(stored);
 const settings={repo:'demo/repo',branch:'main',folder:'src',who:'팀 저장소',person:'dev',commit:''};
 await first.save(settings,-1);
 assert.equal(stored.items.length,1);
 const second=newTab();await second.restoreLinks(stored);
 assert.equal(second.data[0].person,'dev');
 await second.save({...settings,person:'lead'},0);
 const third=newTab();await third.restoreLinks(stored);
 assert.equal(third.data.length,1);
 assert.equal(third.data[0].person,'lead');
 console.log('Repository registration across restarts OK');
})();
