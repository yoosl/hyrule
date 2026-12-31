"""WebView language regression with disposable preferences and no game profile."""
from pathlib import Path
import json,re,sys,tempfile,time,traceback
BASE=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(BASE/'src'),str(BASE/'.build/deps')]
from client import launch,wait_js
from service import Atlas,Resources,VERSION,language_at
from updates import Updates

def check():
 with tempfile.TemporaryDirectory(dir=BASE/'.build',prefix='languages-') as f:
    home=Path(f)
    app=Atlas(Resources(),home,lambda:(home/'empty',None,''))
    install=home/'install'
    (install/'Update').mkdir(parents=True)
    receipt=f'升级成功，已从 v1.3.3 更新到 {VERSION}。'
    (install/'Update/result.txt').write_text(receipt,'utf8')
    app.updates=Updates(install,home,BASE/'.build/out',VERSION)
    app.updates.change(automatic=False)
    assert app.command('/language',None)=={'language':'zh-CN'}
    for payload in ({'language':'unknown'},{'language':[]},{'language':'en','x':1}):
        try:app.command('/language',payload)
        except ValueError:continue
        raise AssertionError(payload)
    result=[]
    def run(win):
        js=win.run_js
        def wait(expr):wait_js(win,expr,26)
        def capture(name):
            if '--screens' not in sys.argv:return
            from System import Action
            from System.IO import FileStream,FileMode
            from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat as Format
            time.sleep(.4)
            folder=BASE/'.build/screens'
            folder.mkdir(parents=True,exist_ok=True)
            stream=FileStream(str(folder/('hyrule-'+name+'.png')),FileMode.Create)
            jobs=[]
            def take():jobs.append(win.native.browser.webview.CoreWebView2.CapturePreviewAsync(Format.Png,stream))
            win.native.Invoke(Action(take))
            assert jobs[0].Wait(7000)
            stream.Dispose()
        def report(target):
            words=js("document.querySelector("+json.dumps(target)+").innerText")
            remaining=set(re.findall('[一-鿿]+',words))
            if remaining:print(target,'Chinese left:',list(remaining)[:24])
            if '--detail' in sys.argv:print(target,words[:420])
        try:
            wait("desk.ready && viewReady && atlasWorld.loaded && $('settingsButton')")
            wait("updateView.state?.phase==='idle'")
            js("showSettings('save');showSettings('updates')")
            assert js("$('updateResult').innerText")==receipt
            js("updateTask('status')")
            wait("$('releaseStatus').dataset.phase==='idle'")
            assert js("!$('updateResult').hidden && $('updateResult').textContent")==receipt
            capture('upgrade-first')
            js("paintUpdate({...updateView.state,phase:'available',latest:'v9.9.9',total:1024,done:0,notes:[]})")
            assert js("$('updateResult').hidden && !$('updateResult').textContent"),'old receipt next to new update'
            js("paintUpdate(updateView.state);showUpdateNotice()")
            assert js("$('updateResult').hidden")
            js("showSettings('appearance');showSettings('updates')")
            assert js("$('updateResult').hidden && !$('updateResult').textContent")
            js("$('cancel').click()")
            wait("!$('modal').open")
            js("showSettings('updates')")
            assert js("$('updateResult').hidden")
            capture('upgrade-again')
            js("$('cancel').click()")
            def check_title(name):
                from System import Action
                titles=[]
                win.native.Invoke(Action(lambda: titles.append(str(win.native.Text))))
                assert titles==[name+' '+VERSION],titles
                assert js("document.title")==titles[0]
                assert js("document.querySelector('.ts-title').textContent")==name
                assert js("""(()=>{
                    const heading=getComputedStyle(document.querySelector('.ts-title'))
                    return heading.fontFamily.includes('Hyrule Heading') && heading.fontWeight==='900' &&
                        [...document.querySelectorAll('body,button,option,input,select,textarea,kbd,.item,h2,small,dialog,svg text')]
                            .every(e=>getComputedStyle(e).fontFamily===heading.fontFamily)
                })()""")
                assert js("Array.from(document.querySelectorAll('[data-app-name]')).every(el=>el.textContent===languageUI.brand)")
            check_title('海拉鲁大陆')
            # Only the three outfit clues in the legacy landmark table should disappear.
            raw=json.loads((BASE/'data/land.json').read_bytes())
            clues={'全身充满力量服','快速攀登山崖服','电击抗性增强服'}
            assert js('land')==[row for row in raw if row[3] not in clues]
            assert js("atlasWorld.all.filter(p=>p.name.startsWith('戒心长刀')).every(p=>p.name==='戒心长刀')")
            wait("Array.from(document.fonts).filter(f=>f.family.includes('Hyrule Heading') && f.status==='loaded').length===3")
            assert app.desktop.Typeface=='Hyrule Heading'
            assert js("mapTypeface.includes('Hyrule Heading')")
            # 鲁 needs a separate long horizontal between 田 and 日. The text
            # and font family alone cannot detect a missing stroke in the WOFF.
            assert js("""(()=>{
                const ctx=document.createElement('canvas').getContext('2d')
                ctx.font='900 100px "Hyrule Heading"'
                ctx.fillText('鲁',0,85)
                const pixels=ctx.getImageData(0,0,100,100).data
                const ink=y=>Array.from({length:90},(_,x)=>pixels[(y*100+x+5)*4+3]>127)
                return [55,56,57,58,59,60].some(y=>ink(y).every(Boolean)
                    && !ink(y-7).some(Boolean) && !ink(y+7).some(Boolean))
            })()"""),'Missing or merged horizontal stroke in 鲁'
            capture('title-zh')
            js("$('handbookOpen').click()")
            wait("$('hbDetail')?.innerText.includes('旅人之剑') && $('hbDetail').querySelector('img')?.naturalWidth>0")
            capture('book-zh')
            def press(action,value):
                js(f"""document.querySelector('#handbook [data-b="{action}"][data-bv="{value}"]').click()""")
            def change(key,value):
                js(f"$('{key}').value='{value}';$('{key}').dispatchEvent(new Event('change',{{bubbles:true}}))")
            press('tab','monsters')
            press('jump','Item_Enemy_77')
            assert js("$('hbDetail').innerText.includes('防具强化需求')")
            capture('material-zh')
            press('fusePart','Item_Enemy_77')
            assert js("document.querySelector('.hbCalc b').innerText==='9'")
            capture('fuse-zh')
            press('tab','suggest')
            change('hbSource','manual')
            js("""const input=document.querySelector('[data-qty="Item_Fruit_H"]');input.value=4;input.dispatchEvent(new Event('input',{bubbles:true}))""")
            assert js("$('hbDetail').innerText.includes('等级 3')")
            capture('recommend-zh')
            js("document.querySelector('#hbDetail [data-b=load]').click()")
            assert js("$('hbDetail').innerText.includes('3:20')")
            capture('pot-zh')
            press('tab','weapons')
            press('map','Weapon_Sword_106')
            wait("forgeMapActive() && forge.map.pins.length>0 && $('hbReturn')")
            capture('map-weapons')
            js("$('hbReturn').click()")
            assert js("$('modal').open&&$('hbDetail').innerText.includes('旅人之剑')")
            js("$('cancel').click();closeForge()")
            js("document.documentElement.dataset.theme='parchment'")
            capture('title-light')
            js("document.documentElement.dataset.theme='forest'")
            js("showSettings('appearance')")
            wait("$('language') && $('language').value==='zh-CN'")
            capture('zh')
            js("$('language').value='en';$('language').onchange()")
            wait("document.documentElement.lang==='en' && $('dialogTitle').textContent==='Settings'")
            assert language_at(home)=='en'
            check_title('hyrule')
            # A missing Latin glyph silently falls back to another family even
            # when the correct font is first in the computed CSS stack.
            assert js("""(()=>{
                const ctx=document.createElement('canvas').getContext('2d')
                ctx.font='900 100px "Hyrule Heading"'
                const widths=[74,71,50,72,29,70]
                return [...languageUI.brand].every((letter,i)=>
                    Math.abs(ctx.measureText(letter).width-widths[i])<0.1)
            })()"""),'English heading uses fallback glyphs'
            assert js("Object.keys(settingsSections).length===13")
            assert js("languageUI.english('监视堡垒')==='Lookout Landing'")
            unlocalized=js("""(()=>{
                const texts=[...land.map(v=>v[3]),...atlasWorld.all.map(p=>p.name),...forgeData.materials,
                    ...items.flatMap(a=>[a.name,a.base?.name,a.set,a.bonus,a.note])]
                return [...new Set(texts.filter(v=>v&&/[一-鿿]/.test(languageUI.english(v))))].slice(0,15)
            })()""")
            assert not unlocalized,unlocalized
            report('#modal')
            capture('language')
            for key in js('Object.keys(settingsSections)'):
                js("showSettings("+json.dumps(key)+")")
                report('#settingsPage')
                assert not re.search('[一-鿿]',js("$('settingsPage').innerText")),key
                assert js("$('settingsPage').scrollWidth<=$('settingsPage').clientWidth+1"),key
                if key=='environment':
                    js("$('envPreview').click();$('envSlider').value=1125;$('envSlider').oninput();$('envSlider').onchange()")
                    js("$('envSelect').value='thunderRain';$('envSelect').onchange()")
                    wait("$('envWeather').textContent==='Thundershowers' && $('envTime').textContent==='18:45'")
                    assert js("$('envSelect').options.length===11 && $('environmentDock').innerText.includes('Preview')")
                    assert not re.search('[一-鿿]',js("$('settingsPage').innerText"))
                    js("$('envResume').click();document.querySelector('[data-env=clock]').click()")
                    wait("environment.reading.minute==null && $('envEditor').hidden")
                    js("document.querySelector('[data-env=clock]').click()")
                if key=='updates':
                    capture('updates')
                    assert js("$('updateResult').hidden")
                    js('''paintUpdate({...updateView.state, phase:'available', latest:'v1.4.0', notes:['Map'],
                         message:'发现新版本，下载时可以继续使用地图。', done:0, total:4096,
                         savedBytes:2097152, delta:true, count:1, reuse:23})''')
                    assert js("$('updateGo').innerText.includes('4.0 KiB') && !$('updateStats').innerText")
                    assert not re.search('patch|reuse|signature|savings|2.00 MiB|[一-鿿]',js("$('settingsPage').innerText"),re.I)
                    js('''paintUpdate({...updateView.state, phase:'downloading', latest:'v1.4.0', notes:['Map'],
                         message:'正在下载更新…',done:1024,total:4096,rate:1024,file:'程序差分补丁',fallback:true})''')
                    assert js("$('updateStats').innerText.includes('25%') && $('updateStats').innerText.includes('1.0 KiB/s')")
                    assert not re.search('patch|full app|signature|[一-鿿]',js("$('settingsPage').innerText"),re.I)
                    js('''paintUpdate({...updateView.state, phase:'paused', latest:'v1.4.0', notes:['Map'],
                         message:'已暂停，稍后可以继续。',done:1024,total:4096})''')
                    assert js("$('updateGo').innerText.includes('Resume download · 3.0 KiB')")
                    js('paintUpdate(updateView.state)')
            js("$('cancel').click()")
            wait("$('wardrobeView').textContent==='Wardrobe'")
            report('#side')
            report('#map')
            capture('en')
            js("$('handbookOpen').click()")
            wait("$('dialogTitle').innerText==='Field guide'")
            for page in ('weapons','monsters','materials','cook','suggest','fuse'):
                press('tab',page)
                assert not re.search('[一-鿿]',js("$('handbook').innerText")),page
                assert js("['handbook','hbList','hbDetail'].every(k=>$(k).scrollWidth<=$(k).clientWidth+1)"),page
                if page=='monsters':capture('monster-en')
            js("$('cancel').click()")
            js("$('search').value='Elegant Braid';updateList()")
            assert js("visible.some(a=>a.id==='Armor_SexyGown_Head')")
            js("openItem(byId.get('Armor_SexyGown_Head'))")
            wait("$('record').innerText.includes('Elegant Braid')")
            report('#record')
            capture('gear')
            js("back(true);$('reset').click();$('worldView').click();$('worldSearch').value='Lookout Landing';worldRefresh(true)")
            wait("atlasWorld.matches.length>0")
            report('#worldPanel')
            js("openForge('bag')")
            wait("$('matQuery')")
            report('#forgePanel')
            js("showHelp()")
            wait("$('helpSettings')")
            assert 'Start here' in js("$('dialogBody').innerText")
            js("$('release').click()")
            wait("$('dialogTitle').textContent==='Changelog'")
            assert not re.search('[一-鿿]',js("$('dialogBody').innerText"))
            js("$('cancel').click();location.reload()")
            time.sleep(.9)
            wait("typeof languageUI!=='undefined' && languageUI.locale==='en' && atlasWorld.loaded")
            check_title('hyrule')
            js("showSettings('save');$('language').value='ja';$('language').onchange()")
            wait("document.documentElement.lang==='ja' && $('dialogTitle').textContent==='設定'")
            check_title('ハイラル大陸')
            assert language_at(home)=='ja'
            assert js("searchFold('はいらる')===searchFold('ﾊｲﾗﾙ')")
            assert js("languageUI.text('按 Ctrl + F6 恢复鼠标操作')==='Ctrl + F6 でマウス操作に戻ります'")
            assert js("languageUI.text('监视堡垒')==='監視砦' && languageUI.text('典雅发辫')==='優雅な三つ編み'")
            def japaneseView(selector):
                content=js("document.querySelector("+json.dumps(selector)+").innerText")
                if '--detail' in sys.argv:print(selector,content[:460])
                # Only check distinctive simplified characters. Many kanji are shared.
                left=re.findall('[一-鿿]*[读档览进选启暂动摄连击获类图标实头导设较汉译载关显编换缩预请红键锁购结录达储层发优转][一-鿿]*',content)
                assert not left,(selector,sorted(set(left))[:20])
            for key in js("Object.keys(settingsSections)"):
                js("showSettings("+json.dumps(key)+")")
                if key=='appearance':capture('settings-ja')
                japaneseView('#settingsPage')
                assert js("$('settingsPage').scrollWidth<=$('settingsPage').clientWidth+1"),key
            js("$('cancel').click();location.reload()")
            time.sleep(.9)
            wait("typeof languageUI!=='undefined' && languageUI.locale==='ja' && atlasWorld.loaded && viewReady")
            check_title('ハイラル大陸')
            wait("$('wardrobeView').textContent==='防具図鑑'")
            capture('ja')
            from System import Action
            from System.Drawing import Size
            oldsize=win.native.ClientSize
            win.native.Invoke(Action(lambda:setattr(win.native,'ClientSize',Size(990,920))))
            wait("innerWidth<=990")
            js("showSettings('appearance')")
            wait("$('language')?.value==='ja'")
            assert js("['settingsPage','settingsNav','settingsCenter','dialogHead'].every(k=>$(k).scrollWidth<=$(k).clientWidth+1)")
            js("$('cancel').click()")
            win.native.Invoke(Action(lambda:setattr(win.native,'ClientSize',oldsize)))
            time.sleep(.35)
            japaneseView('#side')
            japaneseView('#map')
            js("$('search').value='優雅な三つ編み';updateList()")
            assert js("visible.some(a=>a.id==='Armor_SexyGown_Head')")
            js("openItem(byId.get('Armor_SexyGown_Head'))")
            wait("$('record').innerText.includes('優雅な三つ編み')")
            japaneseView('#record')
            capture('gear-ja')
            js("back(true);$('reset').click();$('worldView').click();$('worldSearch').value='監視砦';worldRefresh(true)")
            wait("atlasWorld.matches.length>0")
            japaneseView('#worldPanel')
            js("$('handbookOpen').click()")
            wait("$('dialogTitle').innerText==='ハイラル図鑑'")
            for page in ('weapons','monsters','materials','cook','suggest','fuse'):
                press('tab',page)
                japaneseView('#handbook')
                assert js("['handbook','hbList','hbDetail'].every(k=>$(k).scrollWidth<=$(k).clientWidth+1)"),page
                if page=='weapons':
                    assert js("$('hbDetail').innerText.includes('旅人の剣')")
                    capture('book-ja')
                    js("$('hbSearch').value='木の矢';$('hbSearch').dispatchEvent(new Event('input',{bubbles:true}))")
                    assert js("$('hbList').innerText.includes('木の矢')")
            js("showHelp()")
            wait("$('helpSettings')?.innerText==='設定を開く'")
            js("$('release').click()")
            wait("$('dialogTitle').textContent==='更新履歴'")
            assert js("$('dialogBody').innerText.includes('初期設定とスマホマップ')")
            js("showSettings('save');$('language').value='en';$('language').onchange()")
            wait("$('wardrobeView').textContent==='Wardrobe'")
            js("$('language').value='zh-CN';$('language').onchange()")
            wait("$('dialogTitle').textContent==='设置中心' && $('wardrobeView').textContent==='服装图鉴'")
            js("showSettings('appearance')")
            wait("$('themeOptions').innerText.includes('海拉鲁绿')")
            assert language_at(home)=='zh-CN'
            assert js("document.documentElement.lang==='zh-CN'")
            check_title('海拉鲁大陆')
            assert not re.search(r'(?<![A-Za-z])(?!(?:F6|F7)\b)[A-Z]\d+', (BASE/'docs/client/更新日志.md').read_text('utf8'))
            result.append('ok')
        except Exception:result.append(traceback.format_exc())
        finally:win.destroy()
    launch(app,run,True)
    assert result==['ok'],result
    print('PASS Chinese, English, Japanese, thirteen settings pages, gear, world, materials, help, changelog, reload and switch back')
if __name__=='__main__':check()
