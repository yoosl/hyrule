"""Check control states, contrast and hit targets in a disposable WebView2 profile."""
import sys, tempfile, time, traceback
from pathlib import Path

BASE=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(BASE/'src'),str(BASE/'.build/deps')]
from client import launch, wait_js
from service import Atlas, Resources, VERSION
from updates import Updates

# Rasterize CSS colors to sRGB so color-mix and rgb() use the same scale.
PROBE="""(()=>{
 const ctx=document.createElement('canvas').getContext('2d',{willReadFrequently:true})
 function luminance(color){
  ctx.clearRect(0,0,1,1)
  ctx.fillStyle=color
  ctx.fillRect(0,0,1,1)
  const rgb=ctx.getImageData(0,0,1,1).data
  if(rgb[3]!==255)throw Error('Expected opaque color '+color)
  const [r,g,b]=Array.from(rgb,n=>n/255).map(v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4)
  return .2126*r+.7152*g+.0722*b
 }
 function ratio(a,b){
  const x=luminance(a),y=luminance(b)
  return (Math.max(x,y)+.05)/(Math.min(x,y)+.05)
 }
 window.labelRatio=(selector,pseudo=null)=>{
  const field=document.querySelector(selector)
  return ratio(getComputedStyle(field,pseudo).color,getComputedStyle(field).backgroundColor)
 }
 window.switchState=()=>{
  const btn=document.querySelector('#settingsFields [data-tune=radar]'),track=btn.querySelector('i')
  const thumb=getComputedStyle(track,'::before'),symbol=getComputedStyle(track,'::after')
  const box=track.getBoundingClientRect(),under=document.elementFromPoint(box.x+box.width/2,box.y+box.height/2)
  return [btn.getAttribute('aria-pressed'),new DOMMatrix(thumb.transform).m41,
   ratio(thumb.backgroundColor,getComputedStyle(track).backgroundColor),
   ratio(thumb.backgroundColor,symbol.borderLeftWidth==='0px'?symbol.backgroundColor:symbol.borderLeftColor),
   under?.closest('button')===btn]
 }
})()"""

def check():
    with tempfile.TemporaryDirectory(dir=BASE/'.build',prefix='controls-') as tmp:
        home=Path(tmp)
        app=Atlas(Resources(),home,lambda:(home/'empty',None,''))
        app.updates=Updates(BASE/'.build/out',home,BASE/'.build/out',VERSION)
        result=[]
        def run(win):
            js=win.run_js
            def wait(expr):wait_js(win,expr,20)
            themes=('forest','parchment','snow','ocean','dusk','ember')
            switch="document.querySelector('#settingsFields [data-tune=radar]')"
            try:
                wait("viewReady && desk.ready && atlasWorld.loaded && document.querySelector('.mk')")
                js(PROBE)
                js("showSettings('guidance')")
                wait("$('guideDefaults')")
                js(switch+".scrollIntoView({block:'center',behavior:'instant'})")
                for theme in themes:
                    js(f"document.documentElement.dataset.theme='{theme}'")
                    positions={}
                    for _ in range(2):
                        time.sleep(.26)
                        state=js("switchState()")
                        pressed,x,track,symbol,hit=state
                        assert hit and min(track,symbol)>=3,(theme,state)
                        positions[pressed]=x
                        js(switch+".click()")
                    assert positions['true']>positions['false']+10,(theme,positions)
                js("showSettings('appearance')")
                wait("$('sidebarWidth') && document.querySelector('#settingsNav [aria-current]')")
                assert js("getComputedStyle($('sidebarWidth')).appearance==='none' || matchMedia('(forced-colors:active)').matches")
                js("$('cancel').click()")
                wait("!$('modal').open")
                js("openCoord()")
                wait("$('xy') && $('modal').open")
                for theme in themes:
                    js(f"document.documentElement.dataset.theme='{theme}'")
                    time.sleep(.24)
                    ratio=js("labelRatio('#xy','::placeholder')")
                    assert ratio and ratio>=4.5,(theme,'coordinate hint',ratio)
                js("$('cancel').click()")
                wait("!$('modal').open")
                js("startGuide({l:'ground',x:-2200,y:1100,h:-33,name:'Test'})")
                wait("document.querySelector('.aimActions [data-aim=stop]')")
                for theme in themes:
                    js(f"document.documentElement.dataset.theme='{theme}'")
                    time.sleep(.25)
                    for selector in ('#layers [aria-pressed=true]','#shelf [aria-pressed=true]',
                                     '.aimActions [data-aim=stop]','.aimActions [data-aim=rebase]'):
                        ratio=js(f"labelRatio('{selector}')")
                        assert ratio and ratio>=4.5,(theme,selector,ratio)
                for locale in ('en','ja','zh-CN'):
                    js(f"languageUI.use('{locale}');guidanceTick()")
                    wait(f"languageUI.locale==='{locale}'")
                    time.sleep(.25)
                    assert js("""(()=>{
                     const panel=$('navPanel'),actions=panel.querySelectorAll('.aimActions button')
                     return panel.clientWidth>=300 && panel.scrollWidth<=panel.clientWidth+1 && actions.length===2 &&
                      [...actions].every(b=>{
                       const r=b.getBoundingClientRect()
                       return r.height>=36 && b.scrollWidth<=b.clientWidth+1 &&
                        document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)?.closest('button')===b
                      })
                    })()"""),locale
                js("document.querySelector('.aimActions [data-aim=stop]').click()")
                wait("!document.querySelector('.aimActions')")
                result.append('ok')
            except Exception:
                result.append(traceback.format_exc())
            finally:
                win.destroy()
        launch(app,run,True)
        assert result==['ok'],result
        print('PASS six palettes, switch hit targets and symbols, label contrast and navigation in three languages')

if __name__=='__main__':check()
