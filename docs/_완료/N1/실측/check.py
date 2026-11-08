"""실제 메뉴·인증·왕복 이동을 검증하고 README 사진을 갱신한다."""
import json
from pathlib import Path
from urllib.parse import unquote
from playwright.sync_api import sync_playwright

output = Path('docs/_완료/N1/실측')
results = []
with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    for width, height in [(1280, 1000), (390, 844)]:
        page = browser.new_page(viewport={'width': width, 'height': height})
        page.goto('http://localhost:8620')
        page.wait_for_load_state('networkidle')
        page.get_by_label('비밀번호를 입력하세요').wait_for()
        assert not page.get_by_role('button', name='팀 생성', exact=True).count()

        def show_menu():
            link = page.get_by_role('link', name='팀 편성', exact=True)
            box = link.bounding_box()
            if not box or box['x'] < 0:
                page.get_by_test_id('stExpandSidebarButton').click()
                page.wait_for_timeout(300)
            box = link.bounding_box()
            assert box and 0 <= box['x'] < width

        def hide_menu():
            button = page.locator('[data-testid="stSidebarCollapseButton"] button')
            box = button.bounding_box()
            if width == 390 and box and 0 <= box['x'] < width:
                button.click()
                page.wait_for_timeout(300)

        show_menu()
        team = page.get_by_role('link', name='팀 편성', exact=True)
        score = page.get_by_role('link', name='점수 관리', exact=True)
        assert team.count() == 1 and score.count() == 1
        assert page.get_by_role('link', name='main', exact=True).count() == 0
        links = {'team': team.get_attribute('href'), 'score': score.get_attribute('href')}
        assert links['team'].endswith('/') and unquote(links['score']).endswith('/점수_관리')
        page.screenshot(path=str(output / f'{width}-login.png'))
        hide_menu()
        page.get_by_label('비밀번호를 입력하세요').fill('test')
        page.get_by_role('button', name='로그인', exact=True).click()
        page.get_by_role('button', name='팀 생성', exact=True).wait_for()
        hide_menu()
        page.get_by_label('팀 구성 입력', exact=True).fill('팀원: 선수A 선수B 선수C 선수D 선수E 선수F 선수G 선수H')
        page.get_by_role('button', name='팀 생성', exact=True).click()
        page.get_by_role('button', name='이대로 확정', exact=True).wait_for(timeout=20000)
        page.wait_for_timeout(1000)
        latest = page.locator('[data-testid="stChatMessage"]').last
        generated = latest.inner_text()
        assert '블루팀' in generated and '골드팀' in generated
        assert all(f'선수{letter}' in generated for letter in 'ABCDEFGH')
        assert page.title() == '풋살 팀 편성'
        result_box = latest.bounding_box()
        page.screenshot(path=str(output / f'{width}-team.png'))
        if width == 1280:
            page.screenshot(path='assets/main-ui.png')
        show_menu()
        score.click()
        page.get_by_role('heading', name='점수 관리', exact=True).wait_for()
        page.get_by_role('button', name='저장', exact=True).wait_for()
        assert not page.get_by_label('비밀번호를 입력하세요').count()
        assert page.title() == '풋살 팀 편성'
        score_url = unquote(page.url)
        assert score_url.endswith('/점수_관리')
        page.screenshot(path=str(output / f'{width}-scores.png'))
        show_menu()
        page.get_by_role('link', name='팀 편성', exact=True).click()
        page.get_by_role('button', name='이대로 확정', exact=True).wait_for()
        assert not page.get_by_label('비밀번호를 입력하세요').count()
        assert page.locator('[data-testid="stChatMessage"]').last.inner_text() == generated
        results.append({'viewport': [width, height], 'links': links, 'score_url': score_url,
                        'page_title': page.title(), 'result_box': result_box,
                        'round_trip_authenticated': True, 'result_preserved': True})
        print(f'{width}x{height}: Korean menu and authenticated round trip passed', flush=True)
        page.close()

    guest = browser.new_page()
    guest.goto('http://localhost:8620/점수_관리')
    guest.wait_for_load_state('networkidle')
    guest.get_by_label('비밀번호를 입력하세요').wait_for()
    assert not guest.get_by_role('button', name='저장', exact=True).count()
    guest.screenshot(path=str(output / 'score-direct-login.png'))
    results.append({'direct_score_without_auth': 'login required; save button absent'})
    guest.close()
    browser.close()
(output / 'results.json').write_text(json.dumps(results, ensure_ascii=False, indent=2))
print(json.dumps(results, ensure_ascii=False, indent=2))
print('PASS: Korean links, two page round trips, authentication, title, results, README screenshot')
