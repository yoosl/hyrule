// Compile together with src/GameMarker.cs. Uses only an off-screen bitmap and a hidden HWND.
using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.Drawing.Text;
using System.Runtime.InteropServices;

namespace AtlasDesktop {
    class MarkerWindowTest {
        [DllImport("user32.dll")] static extern int GetWindowLong(IntPtr h,int n);
        [DllImport("user32.dll")] static extern IntPtr SendMessage(IntPtr h,int msg,IntPtr w,IntPtr l);
        static void Check(bool ok){if(!ok)throw new Exception("Marker check failed");}
        [STAThread] public static void Main() {
            Check(GameMarker.Viewport(new Rectangle(-1920,0,1920,1200),16.0/9)==new Rectangle(-1920,60,1920,1080));
            Check(GameMarker.Viewport(new Rectangle(5,20,2560,1080),16.0/9)==new Rectangle(325,20,1920,1080));
            using(var fonts=new PrivateFontCollection()) {
                fonts.AddFontFile("src/web/hyrule.ttf");
                var family=fonts.Families[0];
                using(var font=new Font(family,14))
                using(var window=new GameMarker(font,true)) {
                    int mask=0x080800a0;
                    Check((GetWindowLong(window.Handle,-20)&mask)==mask);
                    Check(SendMessage(window.Handle,0x84,IntPtr.Zero,IntPtr.Zero)==new IntPtr(-1));
                    Check(!window.ShowInTaskbar && !window.Visible && window.TopMost);
                    window.Enable(true);
                    Check(window.EnabledForGame);
                    window.Enable(false);
                    Check(!window.EnabledForGame && window.Current==null);
                }
                // Exercise the real cross-thread dispatch path. PID 0 never
                // owns the foreground window, so no test marker is displayed.
                using(var font=new Font(family,14))
                using(var window=new GameMarker(font,false)) {
                    window.Enable(true);
                    Check(window.IsHandleCreated);
                    var queued=typeof(GameMarker).GetField("queued",System.Reflection.BindingFlags.Instance|System.Reflection.BindingFlags.NonPublic);
                    var worker=new System.Threading.Thread(delegate() {
                        for(int i=0;i<100;i++)window.Current=new GameMarker.Frame(0,0,0,0,"pin",i,1.77,"test");
                    });
                    worker.Start();
                    Check(worker.Join(2000));
                    Check((int)queued.GetValue(window)==1 && window.Current.distance==99);
                    window.Current=null;
                    System.Windows.Forms.Application.DoEvents();
                    Check((int)queued.GetValue(window)==0 && window.Current==null && !window.Visible);
                    window.Current=new GameMarker.Frame(0,0,0,0,"edge",42,1.77,"test");
                    System.Windows.Forms.Application.DoEvents();
                    Check((int)queued.GetValue(window)==0 && !window.Visible);
                    window.Enable(false);
                    Check(window.Current==null);
                }
                using(var output=new Bitmap(1168,376))
                using(var g=Graphics.FromImage(output)) {
                    g.Clear(Color.FromArgb(63,91,84));
                    for(int i=0;i<4;i++){
                        string[] names={"海利亚士兵铠甲","Royal Hidden Passage","王族の隠し通路","自定坐标"};
                        var frame=new GameMarker.Frame(1,0,0,0,i==0||i==2?"pin":i==1?"edge":"bearing",i*202+48,1.77,names[i]);
                        using(var b=GameMarker.Draw(family,frame,188,i==2?65:146,i!=2,i==1?110:-40)) {
                            Check(b.GetPixel(0,0).A==0);
                            g.DrawImageUnscaled(b,i%2*584,i/2*188);
                        }
                    }
                    output.Save(".build/marker-preview.png",ImageFormat.Png);
                }
            }
            Console.WriteLine("PASS overlay styles, hit test, viewports and trilingual rendering.");
        }
    }
}
