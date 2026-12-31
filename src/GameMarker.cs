// A small, per-pixel alpha window. At most one paint request waits on the UI thread.
using System;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.Windows.Forms;

namespace AtlasDesktop {
    sealed class GameMarker : Form {
        internal sealed class Frame {
            internal readonly int pid,distance;
            internal readonly double x,y,angle,aspect;
            internal readonly string mode,name;
            internal readonly long time=Stopwatch.GetTimestamp();
            internal Frame(int process,double u,double v,double rotation,string kind,int meters,double ratio,string title) {
                pid=process;x=u;y=v;angle=rotation;mode=kind;distance=meters;aspect=ratio;name=title;
            }
        }
        volatile Frame latest;
        int queued;
        internal volatile bool EnabledForGame;
        internal Frame Current {
            get {return latest;}
            set {
                if(!EnabledForGame)value=null;
                if(value==null && latest==null)return;
                latest=value;
                if(testing || !EnabledForGame || !IsHandleCreated)return;
                // Coalesce pending samples, including a clear. Never replay a backlog
                // of camera positions after the desktop UI thread has been busy.
                if(System.Threading.Interlocked.Exchange(ref queued,1)!=0)return;
                try {BeginInvoke(new Action(Flush));}
                catch(InvalidOperationException){System.Threading.Interlocked.Exchange(ref queued,0);}
            }
        }
        void Flush() {
            System.Threading.Interlocked.Exchange(ref queued,0);
            if(!IsDisposed && !Disposing && EnabledForGame)TickFrame();
        }
        readonly Timer watchdog=new Timer {Interval=40};
        readonly FontFamily face;
        readonly bool testing;
        string cache;
        Point last;
        [StructLayout(LayoutKind.Sequential)] struct Rect { public int l,t,r,b; }
        [StructLayout(LayoutKind.Sequential,Pack=1)] struct Blend { public byte op,flags,alpha,format; }
        [DllImport("user32.dll")] static extern IntPtr GetForegroundWindow();
        [DllImport("user32.dll")] static extern uint GetWindowThreadProcessId(IntPtr h,out uint id);
        [DllImport("user32.dll")] static extern bool GetClientRect(IntPtr h,out Rect r);
        [DllImport("user32.dll")] static extern bool ClientToScreen(IntPtr h,ref Point p);
        [DllImport("user32.dll")] static extern bool IsIconic(IntPtr h);
        [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr h,IntPtr order,int x,int y,int w,int height,int flags);
        [DllImport("user32.dll")] static extern bool UpdateLayeredWindow(IntPtr h,IntPtr screen,ref Point pos,ref Size size,IntPtr dc,ref Point origin,int key,ref Blend blend,int flags);
        [DllImport("gdi32.dll")] static extern IntPtr CreateCompatibleDC(IntPtr dc);
        [DllImport("gdi32.dll")] static extern IntPtr SelectObject(IntPtr dc,IntPtr obj);
        [DllImport("gdi32.dll")] static extern bool DeleteObject(IntPtr obj);
        [DllImport("gdi32.dll")] static extern bool DeleteDC(IntPtr dc);

        internal GameMarker(Font font,bool test) {
            testing=test;face=font.FontFamily;
            FormBorderStyle=FormBorderStyle.None;ShowInTaskbar=false;TopMost=true;
            StartPosition=FormStartPosition.Manual;AutoScaleMode=AutoScaleMode.None;
            // The timer only removes stale overlays. Normal paints never wait for it.
            watchdog.Tick+=delegate {
                var frame=Current;
                if(Expired(frame)||Foreground(frame.pid)==IntPtr.Zero)Conceal();
            };
        }
        internal void Enable(bool on) {
            // The window must have an HWND on the UI thread before the first sample.
            if(on&&!testing&&!IsHandleCreated)CreateHandle();
            EnabledForGame=on;
            if(!on){latest=null;Conceal();}
        }
        internal static IntPtr Foreground(int pid) {
            IntPtr handle=GetForegroundWindow();
            uint id;
            if(handle==IntPtr.Zero || GetWindowThreadProcessId(handle,out id)==0 || id!=pid || IsIconic(handle))return IntPtr.Zero;
            return handle;
        }
        protected override bool ShowWithoutActivation { get { return true; } }
        protected override CreateParams CreateParams {
            get {
                var p=base.CreateParams;
                // TOOLWINDOW | LAYERED | TRANSPARENT | NOACTIVATE
                p.ExStyle|=0x80|0x80000|0x20|0x08000000;
                return p;
            }
        }
        protected override void WndProc(ref Message msg) {
            if(msg.Msg==0x84){msg.Result=new IntPtr(-1);return;}
            base.WndProc(ref msg);
        }
        protected override void Dispose(bool disposing) {
            if(disposing){EnabledForGame=false;latest=null;watchdog.Dispose();}
            base.Dispose(disposing);
        }
        static bool Expired(Frame frame) {
            return frame==null || Stopwatch.GetTimestamp()-frame.time>(frame.mode=="voice"?Stopwatch.Frequency:Stopwatch.Frequency/10);
        }
        void Conceal() {
            watchdog.Stop();
            if(Visible)Hide();
            cache=null;
        }
        internal static Rectangle Viewport(Rectangle r,double aspect) {
            int w=Math.Min(r.Width,(int)Math.Round(r.Height*aspect));
            int h=Math.Min(r.Height,(int)Math.Round(r.Width/aspect));
            return new Rectangle(r.Left+(r.Width-w)/2,r.Top+(r.Height-h)/2,w,h);
        }
        static int Clamp(int v,int lo,int hi) {return Math.Max(lo,Math.Min(hi,v));}
        void TickFrame() {
            var f=Current;
            if(Expired(f)){Conceal();return;}
            IntPtr target=Foreground(f.pid);
            Rect client;
            var origin=new Point();
            if(target==IntPtr.Zero || !GetClientRect(target,out client) || !ClientToScreen(target,ref origin)) {Conceal();return;}
            var area=Viewport(new Rectangle(origin.X,origin.Y,client.r,client.b),f.aspect);
            if(area.Width<360||area.Height<220){Conceal();return;}
            if(f.mode=="voice") {
                var areaWidth=Clamp((int)(area.Width*.71),300,2000);
                int areaHeight=Clamp((int)(area.Height*.14),72,290);
                var position=new Point(area.Left+(area.Width-areaWidth)/2,
                    area.Bottom-areaHeight-(int)(area.Height*.105));
                string id=areaWidth+"|"+areaHeight+"|"+f.name;
                if(cache!=id) {
                    using(var picture=DrawCaption(face,f.name,areaWidth,areaHeight)) {
                        if(!Present(picture,position)){Conceal();return;}
                    }
                    cache=id;
                }
                Place(position,areaWidth,areaHeight);
                return;
            }
            int height=Clamp((int)Math.Round(area.Height*94/950.0),75,245);
            double scale=height/94.0;
            int width=(int)Math.Ceiling(292*scale),margin=(int)Math.Ceiling(8*scale);
            int x=area.Left+(int)Math.Round((f.x+1)*.5*area.Width);
            int y=area.Top+(int)Math.Round((f.y+1)*.5*area.Height);
            bool pin=f.mode=="pin",above=y>=area.Top+height;
            int left=Clamp(x-width/2,area.Left+margin,area.Right-width-margin);
            int top=pin?y-(int)Math.Round((above?86:8)*scale):Clamp(y-height/2,area.Top+margin,area.Bottom-height-margin);
            int anchor=pin?Clamp((int)Math.Round((x-left)/scale),9,283):146;
            int angle=(int)Math.Round(f.angle);
            var pos=new Point(left,top);
            string key=String.Join("|",height,anchor,above,angle,f.mode,f.distance,f.name);
            if(cache!=key) {
                using(var surface=Draw(face,f,height,anchor,above,angle)) {
                    if(!Present(surface,pos)){Conceal();return;}
                }
                cache=key;
            }
            Place(pos,width,height);
        }
        internal static Bitmap DrawCaption(FontFamily face,string text,int width,int height) {
            string[] lines=text.Split(new[]{'\n'},2);
            var image=new Bitmap(width,height,PixelFormat.Format32bppPArgb);
            float px=Math.Min(width/36f,height/4.45f);
            using(var g=Graphics.FromImage(image))
            using(var small=new Font(face,px*.68f,FontStyle.Regular,GraphicsUnit.Pixel))
            using(var gold=new SolidBrush(Color.FromArgb(255,225,153)))
            using(var plate=new LinearGradientBrush(new Rectangle(0,0,width,height),
                        Color.FromArgb(157,6,24,25),Color.FromArgb(216,6,22,23),90f))
            using(var format=new StringFormat {Alignment=StringAlignment.Center,LineAlignment=StringAlignment.Center}) {
                g.SmoothingMode=SmoothingMode.AntiAlias;
                g.TextRenderingHint=System.Drawing.Text.TextRenderingHint.AntiAliasGridFit;
                g.FillRectangle(plate,0,0,width,height);
                var body=lines.Length==2?lines[1]:text;
                var room=new RectangleF(width*.035f,height*.30f,width*.93f,height*.64f);
                g.DrawString(lines.Length==2?lines[0]:"",small,gold,
                            new RectangleF(3,0,width-6,height*.33f),format);
                for(float size=px;;size-=1) {
                    using(var font=new Font(face,size,FontStyle.Regular,GraphicsUnit.Pixel)) {
                        if(size>9&&g.MeasureString(body,font,(int)room.Width,format).Height>room.Height)continue;
                        g.DrawString(body,font,Brushes.White,room,format);
                        break;
                    }
                }
            }
            return image;
        }
        void Place(Point pos,int width,int height) {
            int left=pos.X,top=pos.Y;
            if(Current==null || !EnabledForGame){Conceal();return;}
            if(!Visible) {
                Show();
                watchdog.Start();
                SetWindowPos(Handle,new IntPtr(-1),left,top,width,height,0x10);
            } else if(last!=pos)SetWindowPos(Handle,new IntPtr(-1),left,top,0,0,0x11);
            last=pos;
        }
        bool Present(Bitmap surface,Point pos) {
            IntPtr dc=CreateCompatibleDC(IntPtr.Zero);
            if(dc==IntPtr.Zero)return false;
            IntPtr bitmap=IntPtr.Zero,old=IntPtr.Zero;
            try {
                bitmap=surface.GetHbitmap(Color.FromArgb(0));
                old=SelectObject(dc,bitmap);
                var blend=new Blend {alpha=255,format=1};
                var size=surface.Size;
                var source=Point.Empty;
                return UpdateLayeredWindow(Handle,IntPtr.Zero,ref pos,ref size,dc,ref source,0,ref blend,2);
            } finally {
                if(old!=IntPtr.Zero)SelectObject(dc,old);
                if(bitmap!=IntPtr.Zero)DeleteObject(bitmap);
                DeleteDC(dc);
            }
        }
        static GraphicsPath Capsule(float x,float y,float w,float h) {
            var path=new GraphicsPath();
            path.AddArc(x,y,h,h,90,180);
            path.AddArc(x+w-h,y,h,h,-90,180);
            path.CloseFigure();
            return path;
        }
        internal static Bitmap Draw(FontFamily family,Frame f,int height,int anchor,bool above,int angle) {
            float scale=height/94f;
            var surface=new Bitmap((int)Math.Ceiling(292*scale),height,PixelFormat.Format32bppPArgb);
            using(var g=Graphics.FromImage(surface))
            using(var font=new Font(family,16,FontStyle.Regular,GraphicsUnit.Pixel))
            using(var small=new Font(family,15,FontStyle.Regular,GraphicsUnit.Pixel))
            using(var gold=new SolidBrush(Color.FromArgb(255,221,130)))
            using(var dark=new SolidBrush(Color.FromArgb(231,10,34,35)))
            using(var rim=new Pen(Color.FromArgb(215,247,211,127),1.25f))
            using(var shade=new Pen(Color.FromArgb(200,5,23,24),4))
            using(var format=new StringFormat {LineAlignment=StringAlignment.Center,Trimming=StringTrimming.EllipsisCharacter,FormatFlags=StringFormatFlags.NoWrap}) {
                g.SmoothingMode=SmoothingMode.AntiAlias;g.TextRenderingHint=System.Drawing.Text.TextRenderingHint.AntiAliasGridFit;
                g.ScaleTransform(scale,scale);
                bool pin=f.mode=="pin";
                string meters=f.distance+" m";
                float mw=g.MeasureString(meters,small).Width;
                float extra=pin?0:32;
                float text=Math.Min(234-extra-mw,g.MeasureString(f.name,font).Width+3);
                float w=text+mw+44+extra;
                float x=(292-w)*.5f,y=pin?(above?4:54):29;
                if(pin) {
                    int tip=above?86:8,dir=above?-1:1,cy=tip+dir*28;
                    float joint=Math.Max(x+18,Math.Min(x+w-18,anchor));
                    PointF[] stem={new PointF(anchor,tip),new PointF(anchor,cy),new PointF(joint,y+18)};
                    g.DrawLines(shade,stem);g.DrawLines(rim,stem);
                    PointF[] diamond={new PointF(anchor,cy-12),new PointF(anchor+10,cy),new PointF(anchor,cy+12),new PointF(anchor-10,cy)};
                    g.DrawPolygon(shade,diamond);g.FillPolygon(gold,diamond);
                    g.FillPolygon(dark,new[]{new PointF(anchor,cy-7),new PointF(anchor+6,cy),new PointF(anchor,cy+7),new PointF(anchor-6,cy)});
                    g.FillEllipse(Brushes.White,anchor-2,cy-2,4,4);
                    g.FillEllipse(dark,anchor-5,tip-5,10,10);
                    g.FillEllipse(gold,anchor-3,tip-3,6,6);
                }
                using(var plate=Capsule(x,y,w,36)) {
                    g.DrawPath(shade,plate);g.FillPath(dark,plate);g.DrawPath(rim,plate);
                }
                if(!pin) {
                    var saved=g.Save();
                    g.TranslateTransform(x+20,y+18);g.RotateTransform(angle);
                    g.FillPolygon(gold,new[]{new Point(0,-12),new Point(9,9),new Point(0,5),new Point(-9,9)});
                    g.Restore(saved);
                }
                float tx=x+15+extra,divider=tx+text+5;
                g.DrawString(f.name,font,Brushes.White,new RectangleF(tx,y,text,36),format);
                g.DrawLine(rim,divider,y+11,divider,y+25);
                g.DrawString(meters,small,gold,new RectangleF(divider+9,y,mw+4,36),format);
            }
            return surface;
        }
    }
}
