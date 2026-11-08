import json,sys
from pathlib import Path
from playwright.sync_api import sync_playwright
port,label=sys.argv[1:3]
out=Path('docs/_완료/U1/화면')
out.mkdir(exist_ok=True)
rows=[]
with sync_playwright() as p:
 b=p.chromium.launch(headless=True)
 for w,h in [(1280,800),(390,844)]:
  page=b.new_page(viewport={'width':w,'height':h})
  page.goto(f'http://localhost:{port}')
  page.wait_for_load_state('networkidle')
  page.get_by_label('비밀번호를 입력하세요').fill('test')
  page.get_by_role('button',name='로그인',exact=True).click()
  area=page.get_by_label('팀 구성 입력')
  area.wait_for()
  page.wait_for_timeout(500)
  def record(stage,locator):
   page.wait_for_timeout(700)
   box=locator.bounding_box()
   scroll=page.locator('[data-testid="stMain"], [data-testid="stAppScrollToBottomContainer"]').evaluate('(e)=>({top:e.scrollTop,height:e.scrollHeight,client:e.clientHeight})')
   rows.append(dict(size=f'{w}x{h}',stage=stage,box=box,scroll=scroll,in_view=bool(box and box['x']>=0 and box['x']+box['width']<=w and box['y']>=0 and box['y']+box['height']<=h)))
   if stage.endswith('busy'):
    user=page.locator('[data-testid="stChatMessage"]:has([data-testid="stChatMessageAvatarUser"])').last
    rows[-1]['user_box']=user.bounding_box()
    rows[-1]['confirm_visible']=page.get_by_role('button',name='이대로 확정',exact=True).is_visible()
    rows[-1]['input_disabled']=page.locator('[data-testid="stChatInput"] textarea').is_disabled() if label == 'after' else None
   if stage == 'confirm':
    rows[-1]['input_disabled']=page.locator('[data-testid="stChatInput"] textarea').is_disabled() if label == 'after' else None
   page.screenshot(path=str(out/f'{label}-{w}-{stage}.png'))
   Path(f'/tmp/u1-spike/{label}.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2))
   print(f'{label} {w} {stage}: {scroll}, box={box}',flush=True)
  for n in (1,2):
   if not area.is_visible():
    page.locator('[data-testid="stExpander"] summary').first.click()
   area.fill('팀원: a b c d e f g h')
   page.get_by_role('button',name='팀 생성',exact=True).click()
   progress=page.get_by_text('팀 생성 중 ..',exact=True)
   progress.wait_for()
   record(f'generate{n}-busy',progress)
   progress.wait_for(state='detached',timeout=20000)
   page.get_by_role('button',name='이대로 확정',exact=True).wait_for(timeout=20000)
   record(f'generate{n}-result',page.locator('[data-testid="stChatMessage"]').last)
  chat=page.locator('[data-testid="stChatInput"] textarea')
  chat.fill('다시 섞어줘')
  chat.press('Enter')
  progress=page.get_by_text('수정 반영 중 ..',exact=True)
  progress.wait_for()
  record('feedback-busy',progress)
  rows[-1]['user_visible']=page.get_by_text('다시 섞어줘',exact=True).count()>0
  rows[-1]['confirm_visible']=page.get_by_role('button',name='이대로 확정',exact=True).is_visible()
  if rows[-1]['user_visible']:
   rows[-1]['user_box']=page.get_by_text('다시 섞어줘',exact=True).bounding_box()
  progress.wait_for(state='detached',timeout=25000)
  record('feedback-result',page.locator('[data-testid="stChatMessage"]').last)
  page.get_by_role('button',name='이대로 확정',exact=True).click()
  page.get_by_role('button',name='이대로 확정',exact=True).wait_for(state='detached')
  record('confirm',page.locator('[data-testid="stChatMessage"]').last)
  if label == 'after':
   assert page.title() == '풋살 팀 편성'
   page.get_by_text('단톡방 복사용 텍스트',exact=True).click()
   copied=page.locator('[data-testid="stCode"] pre').inner_text()
   assert '총점' not in copied and '(3' not in copied
   assert all(name in copied.splitlines() for name in 'abcdefgh')
   page.screenshot(path=str(out/f'{label}-{w}-copy.png'))
  page.close()
 b.close()
Path(f'/tmp/u1-spike/{label}.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2))
destination=Path('docs/_완료/U1/스파이크')/f'{label}.json'
destination.write_text(json.dumps(rows,ensure_ascii=False,indent=2))
if label == 'after':
 assert len(rows) == 14 and all(r['in_view'] for r in rows)
 for r in rows:
  if r['stage'].endswith('busy'):
   user=r['user_box']; height=int(r['size'].split('x')[1])
   assert user['y'] >= 0 and user['y']+user['height'] <= height, r
   assert not r['confirm_visible'] and r['input_disabled'], r
  if r['stage'] == 'confirm':
   assert r['scroll']['top'] > 0 and r['input_disabled'], r
 print('PASS: 14/14 viewport checks; busy user visible, input disabled, confirm absent; confirmation preserved; scoreless copy verified')
else:
 print(json.dumps(rows,ensure_ascii=False))
