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
            internal readonly int level,pulseAge,spacing;
            internal readonly bool found,reduced;
            internal int Age { get { return pulseAge+(int)((Stopwatch.GetTimestamp()-time)*1000/Stopwatch.Frequency); } }
            internal Frame(int process,int strength,int age,bool arrival,bool reduceMotion,int spacing)
                : this(process,0,0,0,"sensor",0,16.0/9,"") {
                level=strength;pulseAge=age;this.spacing=spacing;found=arrival;reduced=reduceMotion;
            }
            internal readonly double x,y,angle,aspect;
            internal readonly string mode,name,speaker,place,person;
            internal Frame(int process,string voice,string location,string narrator,string line)
                : this(process,0,0,0,"voice",0,16.0/9,line) {
                speaker=voice;place=location;person=narrator;
            }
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
            // Interpolate a confirmed sensor pulse locally. No timer may start a new beat.
            watchdog.Tick+=delegate {
                var frame=Current;
                if(frame!=null && frame.mode=="sensor")TickFrame();
                else if(Expired(frame)||Foreground(frame.pid)==IntPtr.Zero)Conceal();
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
            if(disposing){
                EnabledForGame=false;latest=null;watchdog.Dispose();ClearWaves();
                foreach(var art in portraits.Values)art.Dispose();
                portraits.Clear();
            }
            base.Dispose(disposing);
        }
        static bool Expired(Frame frame) {
            return frame==null || Stopwatch.GetTimestamp()-frame.time>(frame.mode=="voice"?Stopwatch.Frequency:
                frame.mode=="sensor"?Stopwatch.Frequency*65/100:Stopwatch.Frequency/10);
        }
        void Conceal() {
            watchdog.Stop();ClearWaves();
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
            if(f.mode=="sensor"){ShowSensor(f,area);return;}
            if(f.mode=="voice") {
                var areaWidth=Clamp((int)(area.Width*.555),320,2140);
                int areaHeight=Clamp((int)(area.Height*.174),88,380);
                var position=new Point(area.Left+(area.Width-areaWidth)/2,
                    area.Bottom-areaHeight-(int)(area.Height*.105));
                string id=String.Join("\n",areaWidth,areaHeight,f.speaker,f.place,f.person,f.name);
                if(cache!=id) {
                    Bitmap portrait;
                    portraits.TryGetValue(f.speaker,out portrait);
                    using(var picture=DrawCaption(face,portrait,f.place,f.person,f.name,areaWidth,areaHeight)) {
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
        // Size and inset relative to the actual gameplay area, excluding letterboxing.
        internal static Rectangle SensorBounds(Rectangle area) {
            int d=Clamp((int)Math.Round(area.Height*.104),56,224);
            return new Rectangle(area.Left+(int)(area.Width*.027),area.Bottom-(int)(area.Height*.046)-d,d,d);
        }
        const int WaveMs=880;
        // A pair shares one sequence of transparent wave frames. Lazily
        // rasterize only the phases actually displayed at this window size.
        internal sealed class WaveCache : IDisposable {
            const int Step=16;
            readonly Bitmap[] frames=new Bitmap[WaveMs/Step];
            readonly int size;
            internal WaveCache(int size) { this.size=size; }
            internal void Paint(Graphics target,int age) {
                if(age>=WaveMs)return;
                int index=age/Step;
                if(frames[index]==null) {
                    var image=new Bitmap(size,size,PixelFormat.Format32bppPArgb);
                    using(var g=Graphics.FromImage(image)) {
                        SensorTransform(g,size);
                        SensorWave(g,index*Step);
                    }
                    frames[index]=image;
                }
                target.DrawImageUnscaled(frames[index],0,0);
            }
            public void Dispose() {
                foreach(var image in frames)if(image!=null)image.Dispose();
            }
        }
        static void SensorTransform(Graphics g,int size) {
            g.SmoothingMode=SmoothingMode.AntiAlias;
            g.PixelOffsetMode=PixelOffsetMode.HighQuality;
            g.ScaleTransform(size/112f,size/112f);
            g.TranslateTransform(56,56);
        }
        WaveCache waves;
        int waveSize,lastPhase;
        bool lastFound;
        void ClearWaves() {
            if(waves!=null){waves.Dispose();waves=null;}
            lastPhase=0;
        }
        // Heartbeat latency can move the estimated age backwards by a few
        // frames. A new pulse is separated by at least 275 ms.
        internal static int SensorPhase(int age,int previous,bool found,bool reduced) {
            if(reduced)return WaveMs;
            int phase=Math.Min(age,found?640:WaveMs)/16*16;
            return phase<previous && previous-phase<96 ? previous : phase;
        }
        void ShowSensor(Frame frame,Rectangle area) {
            Rectangle box=SensorBounds(area);
            int age=frame.Age;
            if(frame.found && age>=640){Conceal();return;}
            // Coalesce heartbeats and stop rasterizing between pulses.
            if(waves==null||box.Width!=waveSize) {
                ClearWaves();waveSize=box.Width;waves=new WaveCache(waveSize);
            }
            int phase=SensorPhase(age,frame.found==lastFound?lastPhase:0,frame.found,frame.reduced);
            lastPhase=frame.reduced?0:phase;lastFound=frame.found;
            watchdog.Interval=phase<WaveMs?15:40;
            byte opacity=(byte)(frame.found && !frame.reduced && age>340?(640-age)*255/300:255);
            string id=String.Join("|",box.Width,frame.level,phase,frame.found,frame.reduced,frame.spacing);
            if(cache!=id) {
                using(var picture=DrawSensor(box.Width,frame.level,phase,frame.found,frame.reduced,frame.spacing,waves)) {
                    if(!Present(picture,box.Location,opacity)){Conceal();return;}
                }
                cache=id;
            }
            Place(box.Location,box.Width,box.Height);
        }
        static void Ring(Graphics g,float radius,float width,Color color,float alpha) {
            if(alpha<=0)return;
            using(var p=new Pen(Color.FromArgb((int)(255*Math.Min(1,alpha)),color),width))
                g.DrawEllipse(p,-radius,-radius,2*radius,2*radius);
        }
        static void Disc(Graphics g,float radius,Color color) {
            using(var b=new SolidBrush(color))
                g.FillEllipse(b,-radius,-radius,2*radius,2*radius);
        }
        // Sample a closed ribbon at a fixed set of angles. Thickness changes
        // continuously along the crest; the dimples drift at different rates.
        // Mirror drawMemoryDial in voices.js, including its pulse clock.
        const int WaveSamples=224;
        struct Crest {
            public float x,y,radius,half;
        }
        static float Smooth(float v) {
            v=Math.Max(0,Math.Min(1,v));
            return v*v*(3-2*v);
        }
        static double Notch(double angle,double span) {
            double x=Math.Sin(angle)/span;
            double y=Math.Max(0,1-x*x);
            return y*y;
        }
        static void Band(Graphics g,Crest[] crest,PointF[] points,float scale,float shift,Color color,float alpha) {
            for(int i=0;i<WaveSamples;i++) {
                var c=crest[i];
                float outer=c.radius+c.half*(shift+scale);
                float inner=c.radius+c.half*(shift-scale);
                points[i]=new PointF(outer*c.x,outer*c.y);
                points[points.Length-i-1]=new PointF(inner*c.x,inner*c.y);
            }
            points[WaveSamples]=points[0];
            points[WaveSamples+1]=points[points.Length-1];
            using(var brush=new SolidBrush(Color.FromArgb((int)(255*alpha),color)))
                g.FillPolygon(brush,points,FillMode.Alternate);
        }
        static void SensorWave(Graphics g,int age) {
            if(age>=WaveMs)return;
            float t=age/(float)WaveMs,tail=1-t;
            float r=34+18*(1-tail*tail*tail*tail),width=4.7f-2.25f*t;
            float fade=(.25f+.75f*Smooth(age/54f))*Smooth(tail/.245f);
            float fray=Smooth((t-.08f)/.66f);
            // Soft underglow and a narrow dark edge keep the flash visible on snow.
            Ring(g,r,width+2,Color.FromArgb(33,20,3),.23f*fade);
            Ring(g,r,width+3,Color.FromArgb(255,221,80),.16f*fade*(1-fray*.65f));
            var crest=new Crest[WaveSamples];
            var points=new PointF[2*(WaveSamples+1)];
            for(int i=0;i<WaveSamples;i++) {
                double a=2*Math.PI*i/WaveSamples;
                double grain=Math.Sin(13*a+6*t)+.56*Math.Sin(27*a-8*t)+.42*Math.Sin(52*a+12*t);
                double swirl=Math.Sin(4*a-4*t+.55*Math.Sin(3*a+5*t));
                double cut=Math.Max((.25+1.18*Smooth(t/.48f))*Notch(a-.24-.88*t+.10*Math.Sin(3*a+.5),.15),
                    (.21+1.13*fray)*Notch(a+.22+.8*t+.09*swirl,.165));
                cut=Math.Max(cut,1.28*fray*Notch(2*a-.84+.84*t+.13*swirl,.24));
                double weight=Math.Max(0,1-cut)*(.98+.065*swirl+(.04+.07*fray)*grain);
                crest[i].x=(float)Math.Cos(a);crest[i].y=(float)Math.Sin(a);
                crest[i].radius=r+(float)(.14*swirl+.11*grain);
                crest[i].half=(float)(.5*width*weight);
            }
            Band(g,crest,points,1.35f,0,Color.FromArgb(255,206,58),.26f*fade);
            Band(g,crest,points,1,0,Color.FromArgb(255,241,101),(.92f-.20f*fray)*fade);
            Band(g,crest,points,.55f,-.05f,Color.FromArgb(255,255,179),(.74f-.20f*fray)*fade);
        }
        // Keep the classic pair's tail; at 400 ms per tap, let the older
        // wave finish fading before the third one arrives.
        internal static int PreviousWaveAge(int age,int spacing) {
            int elapsed=age+spacing;
            return spacing>=400 && spacing<480?elapsed+Math.Max(0,elapsed-640)/2:elapsed;
        }
        // Same 112-unit drawing and two independent wave ages as drawMemoryDial.
        internal static Bitmap DrawSensor(int size,int level,int age,bool found,bool reduced,int spacing,WaveCache waves) {
            var image=new Bitmap(size,size,PixelFormat.Format32bppPArgb);
            using(var g=Graphics.FromImage(image)) {
                SensorTransform(g,size);
                var dial=g.Save();
                if(found) {
                    float tail=reduced?0:Math.Max(0,1-age/260f);
                    float zoom=1+.18f*(1-tail*tail*tail);
                    g.ScaleTransform(zoom,zoom);
                }
                using(var path=new GraphicsPath()) {
                    path.AddEllipse(-47,-47,94,94);
                    using(var halo=new PathGradientBrush(path)) {
                        halo.CenterColor=Color.FromArgb(40,255,228,113);
                        halo.SurroundColors=new[]{Color.FromArgb(0,255,228,113)};
                        halo.FocusScales=new PointF(33f/47,33f/47);
                        g.FillEllipse(halo,-47,-47,94,94);
                    }
                }
                Disc(g,34,Color.FromArgb(5,3,5));
                Ring(g,34,1.8f,Color.FromArgb(255,233,146),.31f);
                int active=found?5:level;
                for(int i=0;i<3;i++) {
                    float r=10.55f+5.5f*i;
                    bool lit=active>=i+3;
                    if(lit) {
                        Ring(g,r,10,Color.FromArgb(255,147,0),.10f);
                        Ring(g,r,6,Color.FromArgb(255,173,12),.19f);
                    }
                    Ring(g,r,2.85f,lit?Color.FromArgb(255,236,128):Color.FromArgb(119,115,74),1);
                }
                if(active>=2)Ring(g,6,5,Color.FromArgb(255,153,0),.18f);
                Disc(g,6,active>=2?Color.FromArgb(255,241,116):Color.FromArgb(113,111,57));
                g.Restore(dial);
                if(!found&&!reduced) {
                    g.ResetTransform();
                    if(spacing>0)waves.Paint(g,PreviousWaveAge(age,spacing));
                    waves.Paint(g,age);
                }
            }
            return image;
        }
        // Keep the letters readable over both snow and dark terrain. DrawString
        // uses the same glyph fallback as the rest of the native overlay.
        static void CaptionText(Graphics g,string text,Font font,Brush ink,RectangleF box,StringFormat format) {
            float r=Math.Max(1f,(float)Math.Round(font.Size*.047f));
            using(var shadow=new SolidBrush(Color.FromArgb(200,0,8,10))) {
                foreach(var v in new[]{new PointF(0,r*1.6f),new PointF(-r,0),new PointF(r,0),new PointF(0,-r)}) {
                    var offset=box;offset.Offset(v);
                    g.DrawString(text,font,shadow,offset,format);
                }
            }
            g.DrawString(text,font,ink,box,format);
        }
        // Portraits live only on the caption form. Keep their decoding and framing
        // off the paint path, including during fast subtitle changes.
        readonly System.Collections.Generic.Dictionary<string,Bitmap> portraits =
            new System.Collections.Generic.Dictionary<string,Bitmap>();
        internal int PortraitCount { get { return portraits.Count; } }
        internal void SetPortrait(string key,int size,byte[] pixels) {
            if(portraits.ContainsKey(key)||IsDisposed||Disposing)return;
            portraits[key]=PreparePortrait(key,size,pixels);
        }
        internal static Bitmap PreparePortrait(string key,int size,byte[] pixels) {
            if(size<32||size>512||pixels.Length!=size*size*4)throw new ArgumentException("Portrait dimensions");
            // Feather the edge of the bust into the caption's own background.
            for(int y=0;y<size;y++) {
                float fade=Math.Min(1f,(size-1-y)/(size*.22f));
                for(int x=0;x<size;x++) {
                    int i=(y*size+x)*4+3;
                    float edge=Math.Min(1f,Math.Min(x,size-1-x)/(size*.10f));
                    pixels[i]=(byte)(pixels[i]*fade*edge);
                }
            }
            var art=new Bitmap(size,size,PixelFormat.Format32bppArgb);
            var data=art.LockBits(new Rectangle(0,0,size,size),ImageLockMode.WriteOnly,art.PixelFormat);
            try {Marshal.Copy(pixels,0,data.Scan0,pixels.Length);}
            finally {art.UnlockBits(data);}
            if(key!="zelda" || size!=320)return art;
            // This directory illustration is a two-person composition. Follow
            // the foreground silhouette around the hair, ear and cloak.
            var portrait=new Bitmap(size,size,PixelFormat.Format32bppPArgb);
            using(art)
            using(var g=Graphics.FromImage(portrait))
            using(var ink=new TextureBrush(art))
            using(var outline=new GraphicsPath()) {
                g.SmoothingMode=SmoothingMode.AntiAlias;
                outline.AddLines(new[]{new Point(0,0),new Point(194,0),new Point(204,39),
                    new Point(218,61),new Point(235,83),new Point(245,118),new Point(244,125),
                    new Point(254,124),new Point(251,136),new Point(243,144),new Point(241,157),
                    new Point(229,178),new Point(229,185),new Point(242,190),new Point(244,196),
                    new Point(260,206),new Point(269,223),new Point(283,245),new Point(291,276),
                    new Point(292,312),new Point(300,320),new Point(0,320)});
                outline.CloseFigure();
                g.FillPath(ink,outline);
            }
            return portrait;
        }
        static void CaptionGround(Graphics g,int w,int h,float x,float y) {
            // A soft horizontal vignette stays the same size across every cue.
            using(var path=Capsule(1,1,w-2,h-2))
            using(var dark=new PathGradientBrush(path)) {
                dark.CenterColor=Color.FromArgb(213,16,20,22);
                dark.SurroundColors=new[]{Color.FromArgb(0,12,16,18)};
                dark.FocusScales=new PointF(.79f,.55f);
                g.FillPath(dark,path);
            }
            using(var pool=new GraphicsPath()) {
                pool.AddEllipse(Math.Max(3,x-h*.67f),y-h*.295f,h*1.62f,h*.62f);
                using(var light=new PathGradientBrush(pool)) {
                    light.CenterColor=Color.FromArgb(94,197,146,45);
                    light.SurroundColors=new[]{Color.FromArgb(0,207,160,59)};
                    g.FillPath(light,pool);
                }
            }
        }
        static void EchoRule(Graphics g,float start,float end,float y,float u) {
            var gold=Color.FromArgb(255,223,143);
            using(var fade=new LinearGradientBrush(new PointF(start,y),new PointF(end,y),gold,Color.FromArgb(0,gold)))
            using(var trace=new Pen(Color.FromArgb(63,gold),Math.Max(.65f,u*.03f)))
            using(var pulse=new Pen(fade,Math.Max(1f,u*.056f)))
            using(var bar=new Pen(Color.FromArgb(255,233,173),Math.Max(1.4f,u*.105f))) {
                g.DrawLine(trace,start,y,end-u,y);
                pulse.DashPattern=new[]{2.8f,3.6f};
                pulse.DashCap=DashCap.Round;
                g.DrawLine(pulse,start,y,end-1,y);
                bar.StartCap=bar.EndCap=LineCap.Round;
                float mid=start+(end-start)*.78f;
                for(int i=-3;i<=3;i++) {
                    float x=mid+i*u*.23f,v=u*(.21f-Math.Abs(i)*.065f);
                    g.DrawLine(bar,x,y-v,x,y+v);
                }
            }
        }
        internal static Bitmap DrawCaption(FontFamily face,Bitmap portrait,string place,string person,string body,int width,int height) {
            var image=new Bitmap(width,height,PixelFormat.Format32bppPArgb);
            float u=Math.Min(height/5.65f,width/29f);
            float d=u*2.85f,left=width*.088f,top=height*.02f;
            float x=left+(portrait!=null?d+u*.38f:u*.5f),end=width*.91f;
            using(var g=Graphics.FromImage(image))
            using(var locationFont=new Font(face,Math.Max(9f,u*.61f),FontStyle.Regular,GraphicsUnit.Pixel))
            using(var speakerFont=new Font(face,Math.Max(12f,u*.985f),FontStyle.Regular,GraphicsUnit.Pixel))
            using(var gold=new SolidBrush(Color.FromArgb(255,225,151)))
            using(var ivory=new SolidBrush(Color.FromArgb(255,251,236)))
            using(var header=new StringFormat(StringFormat.GenericTypographic) {
                Alignment=StringAlignment.Near,LineAlignment=StringAlignment.Center,
                FormatFlags=StringFormatFlags.NoWrap,Trimming=StringTrimming.EllipsisCharacter})
            using(var format=new StringFormat(StringFormat.GenericTypographic) {
                Alignment=StringAlignment.Center,LineAlignment=StringAlignment.Center,Trimming=StringTrimming.None}) {
                g.SmoothingMode=SmoothingMode.AntiAlias;
                g.InterpolationMode=InterpolationMode.HighQualityBicubic;
                g.PixelOffsetMode=PixelOffsetMode.HighQuality;
                g.TextRenderingHint=System.Drawing.Text.TextRenderingHint.AntiAliasGridFit;
                CaptionGround(g,width,height,left+d*.55f,height*.31f);
                float lineY=height*.493f;
                if(portrait!=null)g.DrawImage(portrait,new RectangleF(left,top,d,d));
                CaptionText(g,place,locationFont,gold,new RectangleF(x,height*.092f,end-x,height*.153f),header);
                CaptionText(g,person,speakerFont,ivory,new RectangleF(x,height*.234f,end-x,height*.22f),header);
                EchoRule(g,x,end,lineY,u);
                // Keep the text centered under the speaker, on one or two balanced
                // lines. East Asian punctuation and Latin word boundaries use GDI+.
                int max=(int)(width*.835f);
                for(float size=u;;size-=.5f) {
                    using(var font=new Font(face,size,FontStyle.Regular,GraphicsUnit.Pixel)) {
                        int limit=max;
                        var measured=g.MeasureString(body,font,limit,format);
                        if(size>8 && measured.Height>height*.407f)continue;
                        if(measured.Height>font.GetHeight(g)*1.5f) {
                            int low=limit/3;
                            while(limit-low>2) {
                                int mid=(limit+low)/2;
                                if(g.MeasureString(body,font,mid,format).Height>measured.Height)low=mid;
                                else limit=mid;
                            }
                            limit=Math.Min(max,limit+3);
                        }
                        CaptionText(g,body,font,ivory,new RectangleF((width-limit)*.5f,height*.526f,limit,height*.417f),format);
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
        bool Present(Bitmap surface,Point pos,byte opacity=255) {
            IntPtr dc=CreateCompatibleDC(IntPtr.Zero);
            if(dc==IntPtr.Zero)return false;
            IntPtr bitmap=IntPtr.Zero,old=IntPtr.Zero;
            try {
                bitmap=surface.GetHbitmap(Color.FromArgb(0));
                old=SelectObject(dc,bitmap);
                var blend=new Blend {alpha=opacity,format=1};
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
