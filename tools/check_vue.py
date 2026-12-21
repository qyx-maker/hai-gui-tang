"""Built Vue smoke test. Run from the repository root with Playwright and Chrome."""
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def serve():
    import uvicorn
    from server import app, host, library

    failed_once = False
    async def answer(puzzle, context, text):
        nonlocal failed_once
        if text=="还有第二盏灯吗？" and not failed_once:
            failed_once=True
            return None
        return dict(answer="无关", score=0, new_facts=[], repeat=False, comment="", coach="", split="")

    async def screen(*args):
        return []

    host.judge_answer = answer
    host.classify_submission = screen
    host._get_client = lambda: (_ for _ in ()).throw(RuntimeError("offline test"))
    app.HALL_PUZZLES = [*app.HALL_PUZZLES, library._soup(
        "demo_light", "闭馆后的灯", "本格推理", "物理机制",
        ["闭馆那晚，我到旧居展厅检查台灯。", "我关了灯，房间里却还亮着一块。", "值班员让我靠近再看，他的脚步停在门外。"],
        "仅供演示的虚构旧居，拍摄截图和核对界面。", ("台灯", "镜面"), [], ["看灯光"], difficulty="深", flavor="清汤")]
    uvicorn.run(app.app, host="127.0.0.1", port=int(sys.argv[1]), log_level="error", access_log=False)


def exercise(browser, base, password):
    page = browser.new_page(viewport={"width": 1440, "height": 900})
    page.set_default_timeout(10000)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("dialog", lambda dialog: dialog.accept())
    page.on("request", lambda r: errors.append("legacy asset") if "room-backdrop" in r.url or "/static/" in r.url else None)
    view = page.locator
    text = page.get_by_text

    def click(label):
        page.get_by_role("button", name=label, exact=True).click()

    def shot(name):
        if os.environ.get("SHOT_DIR"):
            page.screenshot(path=str(Path(os.environ["SHOT_DIR"])/("shot-"+name+".jpg")), quality=88)

    try:
        assert page.request.get(base+"/").body() == page.request.get(base+"/preview/").body()
        assert page.request.get(base+"/static/app.js").status == 404
        page.goto(base+"/")
        credentials={"username":"测试队友","password":secrets.token_hex(16)}
        assert page.request.post(base+"/api/register",data=credentials).ok
        other=page.request.post(base+"/api/login",data=credentials).json()["token"]
        headers={"Authorization":"Bearer "+other}
        assert page.request.get(base+"/api/admin/overview",headers=headers).status==403
        assert page.request.post(base+"/api/friends",headers=headers,data={"username":"演示房主"}).ok
        view("#entry-username").fill("演示房主")
        view("#entry-password").fill(password)
        view("form.entry-form").evaluate("f=>f.requestSubmit()")
        text("房间大厅", exact=True).wait_for()
        shot("vue-lobby")
        click("管理")
        text("在线账号").wait_for()
        shot("vue-admin")
        view("dialog article").filter(has_text="演示房主").get_by_text("用量").click()
        text("暂无调用").wait_for()
        click("游戏设置")
        view("dialog input[type=number]").fill("7")
        click("保存费用")
        text("已同步到普通房间").wait_for()
        click("关闭　×")
        click("账号与反馈")
        view("dialog textarea").fill("仅用于验收的建议")
        click("提交反馈")
        text("反馈已送达").wait_for()
        click("关闭　×")
        click("管理")
        click("玩家反馈")
        text("仅用于验收的建议").wait_for()
        click("关闭　×")
        click("我的档案")
        text("高光提问",exact=True).wait_for()
        click("关闭　×")
        click("好友")
        click("接受")
        text("我的好友 · 1").wait_for()
        click("关闭　×")
        click("练习与汤库")
        view("dialog .row button").first.click()
        click("退出房间")
        view('[placeholder="房间名"]').fill("雨夜展厅")
        view('[placeholder*="设置口令"]').fill("demo-pass")
        click("创建并进入")
        click("创作")
        view('dialog input[placeholder="标题"]').fill("演示小汤")
        view("dialog form textarea").nth(0).fill("我在展厅里遇见了关灯的值班员。")
        view("dialog form textarea").nth(1).fill("这是用于验证表单保存流程的虚构示例。")
        click("提交到本房间")
        text("已提交，本房间可以选这碗汤").wait_for()
        click("关闭　×")
        click("退出房间")
        click("设置")
        view("dialog label input").fill("雨夜展厅二号")
        click("保存设置")
        text("雨夜展厅二号",exact=True).first.wait_for()
        click("加入")
        view('[placeholder="输入房间口令"]').fill("demo-pass")
        view('[placeholder="输入房间口令"]').press("Enter")
        # A legacy invitation must preserve both the query and the private fragment.
        with page.expect_response(lambda r:r.request.method=="PUT" and r.url.endswith("/guest-invite")) as response:
            page.get_by_role("switch",name="访客加入").click()
        invite=response.value.json()["invite"]
        code=response.value.url.split("/")[-2]
        guest=browser.new_page()
        guest.set_default_timeout(8000)
        guest.goto(base+"/?room="+code+"#guest="+invite)
        guest.locator("#entry-nickname").fill("临时队友")
        guest.locator("#entry-room-password").fill("demo-pass")
        guest.locator("form.entry-form").evaluate("f=>f.requestSubmit()")
        guest.get_by_text("选汤投票",exact=True).wait_for()
        assert not guest.get_by_role("button",name="管理",exact=True).count()
        guest.get_by_role("button",name="退出房间").click()
        guest.locator(".entry-form").wait_for()
        guest.close()
        click("选汤投票")
        view(".soup-search").fill("闭馆")
        view(".picklist li").filter(has_text="闭馆后的灯").first.click()
        click("投这碗")
        ask = view(".ask-bar input").first
        chat = view(".chat-entry input")
        ask.fill("灯的位置重要吗？")
        chat.fill("先核对灯的位置。")
        chat.press("Enter")
        assert ask.input_value()=="灯的位置重要吗？"
        ask.press("Enter")
        view(".verdict").first.wait_for()
        view(".chatter").get_by_text("先核对灯的位置。").wait_for()
        click("收起汤面 ↑")
        view(".reopen").click()
        view(".qa-search").fill("不存在的词")
        text("没有匹配的判答").wait_for()
        view(".qa-search").clear()
        page.reload()
        chat.wait_for()
        view(".verdict").first.wait_for()
        shot("vue-ordinary")
        page.wait_for_timeout(1100)
        ask.fill("还有第二盏灯吗？")
        ask.press("Enter")
        view(".question-log summary").first.click()
        click("带回输入框")
        assert ask.input_value()=="还有第二盏灯吗？"
        page.wait_for_timeout(1100)
        ask.press("Enter")
        view(".verdict").nth(1).wait_for()
        click("结束本轮")
        text("选汤投票",exact=True).wait_for()
        click("退出房间")
        click("管理")
        account=view("dialog article").filter(has_text="测试队友")
        account.get_by_text("封禁",exact=True).click()
        account.get_by_text("解封",exact=True).click()
        account.get_by_text("删除",exact=True).click()
        account.wait_for(state="detached")
        click("房间")
        room=view("dialog article").filter(has_text="雨夜展厅二号")
        room.get_by_text("封禁",exact=True).click()
        room.get_by_text("解封",exact=True).click()
        room.get_by_text("删除",exact=True).click()
        room.wait_for(state="detached")
        click("关闭　×")
        for mode,name,action in [("guided","新手值班","开始新人路线"),("mechanism","机关值班","机制创作")]:
            view('[placeholder="房间名"]').fill(name)
            view('[aria-label="房间模式"]').select_option(mode)
            click("创建并进入")
            click(action)
            if mode=="mechanism":
                text("保存到当前房间").wait_for()
                click("关闭　×")
            else:
                view(".ask-bar input").first.wait_for()
            click("退出房间")
        assert not errors, errors
        print("PASS: admin, permissions, feedback, friends, practice, manage rooms, submit, vote, retry, chat, fold, search, resume, guided, mechanism")
    except Exception:
        print(errors, page.locator("body").inner_text()[-440:])
        raise
    finally:
        page.close()


def main():
    from playwright.sync_api import sync_playwright
    with tempfile.TemporaryDirectory() as tmp:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            port=sock.getsockname()[1]
        password=secrets.token_hex(16)
        env={k:v for k,v in os.environ.items() if not k.startswith(("HAIGUITANG_", "DEEPSEEK_"))}
        env.update(HAIGUITANG_ENV_FILE=tmp+"/none",HAIGUITANG_DATABASE_URL="sqlite:///"+tmp+"/test.db",HAIGUITANG_ADMIN_USER="演示房主",HAIGUITANG_ADMIN_PASSWORD=password)
        proc=subprocess.Popen([sys.executable,__file__,str(port)],cwd=tmp,env=env)
        try:
            for _ in range(120):
                if proc.poll() is not None:
                    raise RuntimeError("temporary server failed")
                with socket.socket() as s:
                    if not s.connect_ex(("127.0.0.1",port)):
                        break
                time.sleep(.1)
            with sync_playwright() as pw:
                browser=pw.chromium.launch(channel="chrome",headless=True)
                exercise(browser,"http://127.0.0.1:"+str(port),password)
        finally:
            proc.terminate()
            proc.wait()


if __name__=="__main__":
    serve() if len(sys.argv)>1 else main()
