// WinForms host for this map only. Commands and window messages run on its UI thread.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Windows.Forms;
using System.Web.Script.Serialization;
using Microsoft.Win32;

namespace AtlasDesktop {
    public sealed class Placement {
        public string device;
        public int left, top, width, height, workWidth, workHeight;
        public bool maximized;
        public Placement() {}
        public Placement(Rectangle bounds, Screen screen, bool max) {
            Rectangle area = screen.WorkingArea;
            device = screen.DeviceName;
            left = bounds.Left - area.Left;
            top = bounds.Top - area.Top;
            width = bounds.Width;
            height = bounds.Height;
            workWidth = area.Width;
            workHeight = area.Height;
            maximized = max;
        }
        public static Rectangle Fit(Rectangle area, Size minimum, Placement p) {
            int w = Math.Min(area.Width, Math.Max(minimum.Width, p.width));
            int h = Math.Min(area.Height, Math.Max(minimum.Height, p.height));
            int dx = Math.Max(0, area.Width - w), dy = Math.Max(0, area.Height - h);
            double x = p.workWidth > p.width ? (double)p.left / (p.workWidth - p.width) : .5;
            double y = p.workHeight > p.height ? (double)p.top / (p.workHeight - p.height) : .5;
            return new Rectangle(area.Left + (int)Math.Round(dx*Math.Min(1,Math.Max(0,x))),
                area.Top + (int)Math.Round(dy*Math.Min(1,Math.Max(0,y))), w, h);
        }
    }
    public sealed class Preferences {
        public bool top, tray, marker;
        public bool remember = true, flight = true, wheel = true, inertia = true, smooth = true;
        public int opacity = 100, speed = 100;
        public string[] keys = {"6:119","6:120","6:121","6:117","6:118"};
        public Placement strip;
        public Placement normal, compact;
        public Dictionary<string,Placement> normalScreens,compactScreens;
    }
    // Standalone, non-activating direction strip. It stays visible when the map is hidden.
    sealed class BearingStrip : Form {
        readonly Action closeStrip, reveal;
        string title="寻宝导航", distance="—", hint="请在地图上选择目标";
        int angle=-1;
        public BearingStrip(Action close,Action restore) {
            closeStrip=close; reveal=restore;
            FormBorderStyle=FormBorderStyle.None;
            StartPosition=FormStartPosition.Manual;
            ShowInTaskbar=false; TopMost=true; DoubleBuffered=true;
            BackColor=Color.FromArgb(14,35,35);
            AccessibleName="寻宝导航悬浮条";
            Point start=Point.Empty;
            MouseDoubleClick+=delegate { Capture=false; reveal(); };
            MouseDown+=delegate(object sender,MouseEventArgs e) {
                if(e.Button!=MouseButtons.Left || e.Clicks!=1) return;
                if(e.X>Width-Height*.38){closeStrip();return;}
                start=e.Location; Capture=true;
            };
            MouseMove+=delegate(object sender,MouseEventArgs e) {
                if(Capture&&e.Button==MouseButtons.Left)
                    Location=new Point(Left+e.X-start.X,Top+e.Y-start.Y);
            };
            MouseUp+=delegate {
                Capture=false;
                var area=Screen.FromControl(this).WorkingArea;
                Location=new Point(Math.Max(area.Left,Math.Min(Left,area.Right-Width)),
                                   Math.Max(area.Top,Math.Min(Top,area.Bottom-Height)));
            };
        }
        protected override bool ShowWithoutActivation { get {return true;} }
        protected override CreateParams CreateParams {
            get { var p=base.CreateParams;p.ExStyle|=0x08000080;return p; }
        }
        protected override void OnFormClosing(FormClosingEventArgs e) {
            if(e.CloseReason==CloseReason.UserClosing) {e.Cancel=true;closeStrip();}
            base.OnFormClosing(e);
        }
        public void UpdateData(string[] data) {
            title=data[0]; distance=data[1]; hint=data[2]; angle=int.Parse(data[3]);
            Invalidate();
        }
        protected override void OnPaint(PaintEventArgs e) {
            var g=e.Graphics;
            var mint=Color.FromArgb(132,239,209);
            var sand=Color.FromArgb(255,222,146);
            var dim=Color.FromArgb(183,209,200);
            g.SmoothingMode=System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
            float s=Height/80f;
            g.ScaleTransform(s,s);
            float w=Width/s;
            using(var edge=new Pen(Color.FromArgb(65,110,99),1))
            using(var pen=new Pen(dim,1.4f))
            using(var brush=new SolidBrush(mint)) {
                g.DrawRectangle(edge,.5f,.5f,w-1,79);
                g.DrawLine(pen,w-21,35,w-11,45);g.DrawLine(pen,w-11,35,w-21,45);
                g.TranslateTransform(40,40);
                g.DrawEllipse(edge,-25,-25,50,50);
                for(int i=0;i<24;i++){g.DrawLine(i%6==0?pen:edge,0,-25,0,i%6==0?-21:-23);g.RotateTransform(15);}
                if(angle>=0){
                    g.RotateTransform(angle);
                    g.FillPolygon(brush,new[]{new PointF(0,-18),new PointF(12,15),new PointF(0,9),new PointF(-12,15)});
                } else g.FillEllipse(brush,-4,-4,8,8);
            }
            g.ResetTransform();
            DrawLabel(g,title,77,12,w-200,29,16,s,FontStyle.Bold,Color.White,false);
            DrawLabel(g,distance,w-128,10,94,31,19,s,FontStyle.Bold,sand,true);
            DrawLabel(g,hint,77,41,w-109,26,13,s,FontStyle.Regular,dim,false);
        }
        void DrawLabel(Graphics g,string text,float x,float y,float width,float height,float size,float s,FontStyle weight,Color color,bool right) {
            using(var f=new Font(Font.FontFamily,size*s,weight,GraphicsUnit.Pixel)){
                var rect=Rectangle.Round(new RectangleF(x*s,y*s,width*s,height*s));
                TextRenderer.DrawText(g,text,f,rect,color,TextFormatFlags.NoPrefix|TextFormatFlags.NoPadding|
                    TextFormatFlags.SingleLine|TextFormatFlags.VerticalCenter|TextFormatFlags.EndEllipsis|
                    (right?TextFormatFlags.Right:TextFormatFlags.Left));
            }
        }
    }
    public sealed class MapWindow : NativeWindow, IDisposable {
        [DllImport("user32.dll",SetLastError=true)] static extern bool RegisterHotKey(IntPtr hwnd,int id,uint modifiers,uint key);
        [DllImport("user32.dll")] static extern bool UnregisterHotKey(IntPtr hwnd,int id);
        [DllImport("user32.dll",EntryPoint="GetWindowLongW")] static extern int GetStyle(IntPtr hwnd,int index);
        [DllImport("user32.dll",EntryPoint="SetWindowLongW",SetLastError=true)] static extern int SetStyle(IntPtr hwnd,int index,int style);
        [DllImport("user32.dll")] static extern bool SetLayeredWindowAttributes(IntPtr hwnd,uint rgb,byte alpha,uint flags);
        [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr hwnd,IntPtr after,int x,int y,int w,int h,uint flags);
        [DllImport("user32.dll")] static extern bool ReleaseCapture();
        [DllImport("user32.dll")] static extern bool PostMessage(IntPtr hwnd,int msg,IntPtr wp,IntPtr lp);
        [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr hwnd);
        const int Layered=0x80000, Transparent=0x20, NoActivate=0x8000000, Ext=-20;
        const int Hotkey=0x312, HotkeyId=0x3C10;
        readonly Form form;
        readonly string file;
        readonly bool testing;
        readonly Size minimum;
        readonly Action<string> publish;
        readonly JavaScriptSerializer json = new JavaScriptSerializer();
        readonly Timer settle = new Timer {Interval=400};
        readonly bool[] bound = new bool[5];
        readonly BearingStrip strip;
        readonly GameMarker marker;
        readonly GameMarker captions,voiceSensor;
        bool voiceEnabled;
        public bool VoiceForeground(int pid) { return GameMarker.Foreground(pid)!=IntPtr.Zero; }
        public void SetVoiceEnabled(bool on) {
            if(disposed||form.IsDisposed||voiceEnabled==on)return;
            if(form.InvokeRequired) {
                try {form.BeginInvoke(new Action(delegate {SetVoiceEnabled(on);}));}
                catch(InvalidOperationException) {}
                return;
            }
            voiceEnabled=on;
            captions.Enable(on);
            voiceSensor.Enable(on);
            pulse.Enabled=on||cfg.marker||strip.Visible;
        }
        public void SetVoiceSensor(int pid,int level,int age,bool found,bool reduced,int spacing) {
            voiceSensor.Current=pid<=0||level<=0?null:new GameMarker.Frame(pid,level,age,found,reduced,spacing);
        }
        public int VoicePortraitCount { get { return captions.PortraitCount; } }
        public void SetVoicePortrait(string speaker,int size,string pixels) {
            captions.SetPortrait(speaker,size,Convert.FromBase64String(pixels));
        }
        public void SetVoiceCaption(int pid,string speaker,string place,string person,string text) {
            captions.Current=pid<=0||String.IsNullOrEmpty(text)?null:
                new GameMarker.Frame(pid,speaker,place,person,text);
        }
        public bool MarkerEnabled { get { return marker.EnabledForGame; } }
        public bool MarkerForeground(int pid) { return marker.EnabledForGame && GameMarker.Foreground(pid)!=IntPtr.Zero; }
        public void ClearMarker() { marker.Current=null; }
        public void SetMarker(int pid,double x,double y,double angle,string mode,int distance,double aspect,string name) {
            if(MarkerEnabled)marker.Current=new GameMarker.Frame(pid,x,y,angle,mode,distance,aspect,name);
        }
        void ToggleMarker(bool on) {
            cfg.marker=on;
            marker.Enable(on);
            pulse.Enabled=on||strip.Visible||voiceEnabled;
        }
        readonly Timer pulse = new Timer {Interval=150};
        DateTime lastData;
        readonly Preferences cfg;
        readonly NotifyIcon tray;
        readonly ContextMenuStrip menu;
        // WinForms builds Font with GDI+, while TextRenderer and the tray use GDI.
        // Register only within this process, and release both handles on close.
        [DllImport("gdi32.dll",CharSet=CharSet.Unicode)]
        static extern int AddFontResourceEx(string path,uint flags,IntPtr reserved);
        [DllImport("gdi32.dll",CharSet=CharSet.Unicode)]
        static extern bool RemoveFontResourceEx(string path,uint flags,IntPtr reserved);
        const uint PrivateFont=0x10;
        readonly System.Drawing.Text.PrivateFontCollection faces=new System.Drawing.Text.PrivateFontCollection();
        readonly Font uiFont;
        readonly string localFace;
        public string Typeface { get { return menu.Font.Name; } }
        bool english,japanese;
        public void SetLanguage(string language, string name, string version) {
            if (disposed || form.IsDisposed) return;
            if (form.InvokeRequired) {
                form.Invoke(new Action(delegate { SetLanguage(language,name,version); }));
                return;
            }
            english=language=="en";japanese=language=="ja";
            form.Text=name+" "+version;
            tray.Text=name;
            string[] labels=japanese?
                new[]{"マップを表示","マップを隠す","","常に手前に表示","ミニモード","クリック透過","","ナビバー","通常表示に戻す","マップを終了"}:english?
                new[]{"Show map","Hide map","","Always on top","Mini mode","Click-through","","Navigation bar","Restore window","Quit hyrule"}:
                new[]{"显示地图","隐藏地图","","窗口置顶","迷你模式","鼠标穿透","","导航悬浮条","恢复普通窗口","退出地图"};
            for(int i=0;i<labels.Length;i++) if(labels[i]!="")menu.Items[i].Text=labels[i];
            strip.AccessibleName=japanese?"お宝ナビバー":english?"Navigation overlay":"寻宝导航悬浮条";
        }
        readonly Icon icon;
        bool mini, pass, exiting, busy, disposed, writeFailed;
        int revision;
        Placement regular, small;
        readonly Dictionary<string,Placement> regularScreens,smallScreens;

        public MapWindow(Form window, string path, string iconPath, string fontPath, bool hiddenTest, Action<string> onChanged) {
            form=window; file=path; testing=hiddenTest; publish=onChanged; minimum=form.MinimumSize;
            try {
                if (File.Exists(file) && new FileInfo(file).Length<32768)
                    cfg=json.Deserialize<Preferences>(File.ReadAllText(file));
            } catch { cfg=null; }
            if (cfg==null) cfg=new Preferences();
            cfg.opacity=Limit(cfg.opacity,20,100);
            cfg.speed=Limit(cfg.speed,50,200);
            var defaults=testing ? new []{"7:130","7:131","7:132","7:133","7:134"} : new Preferences().keys;
            if (cfg.keys!=null && cfg.keys.Length==3) {
                for(int i=3;i<defaults.Length;i++) if(cfg.keys.Contains(defaults[i]))defaults[i]="";
                cfg.keys=cfg.keys.Concat(defaults.Skip(3)).ToArray();
            }
            if (cfg.keys==null || cfg.keys.Length!=bound.Length || testing&&!File.Exists(file)) cfg.keys=defaults;
            strip=new BearingStrip(delegate { ShowStrip(false); },delegate { Reveal(true); });
            strip.MouseUp+=delegate { RememberStrip();Save(); };
            pulse.Tick+=delegate {
                if((!strip.Visible&&!cfg.marker&&!voiceEnabled)||disposed)return;
                // A fullscreen game can occlude the WebView and throttle its
                // timers while Windows still reports the main form as visible.
                if(!form.Visible||form.WindowState==FormWindowState.Minimized||!form.ContainsFocus) Send("atlas-pulse");
                if(strip.Visible&&(DateTime.UtcNow-lastData).TotalSeconds>4)
                    strip.UpdateData(japanese?new[]{"位置情報を一時停止中","—","マップへの接続待ち…","-1"}:english?new[]{"Tracking paused","—","Waiting for map…","-1"}:new[]{"定位已暂停","—","等待地图连接…","-1"});
            };
            regular=cfg.normal; small=cfg.compact;
            regularScreens=cfg.normalScreens??new Dictionary<string,Placement>();
            smallScreens=cfg.compactScreens??new Dictionary<string,Placement>();
            CreateHandle(new CreateParams { Caption="AtlasHotkeys", Parent=new IntPtr(-3) });
            for(int i=0;i<bound.Length;i++) {
                if (!ValidKey(cfg.keys[i])) cfg.keys[i]="";
                bound[i]=Bind(i,cfg.keys[i]);
            }
            icon=new Icon(iconPath,32,32);
            menu=new ContextMenuStrip();
            if(AddFontResourceEx(fontPath,PrivateFont,IntPtr.Zero)>0) {
                localFace=fontPath;
                faces.AddFontFile(fontPath);
                uiFont=new Font(faces.Families[0],menu.Font.SizeInPoints,FontStyle.Regular,GraphicsUnit.Point);
                strip.Font=menu.Font=uiFont;
            }
            captions=new GameMarker(uiFont??menu.Font,testing);
            voiceSensor=new GameMarker(uiFont??menu.Font,testing);
            marker=new GameMarker(uiFont??menu.Font,testing);
            ToggleMarker(cfg.marker);
            menu.Items.Add("显示地图",null,delegate { Reveal(true); });
            menu.Items.Add("隐藏地图",null,delegate { HideMap(); });
            menu.Items.Add(new ToolStripSeparator());
            ToolStripMenuItem top=Item("窗口置顶",delegate { Apply("top",(!cfg.top).ToString()); });
            ToolStripMenuItem compact=Item("迷你模式",delegate { Apply("mini",(!mini).ToString()); });
            ToolStripMenuItem through=Item("鼠标穿透",delegate { Apply("pass",(!pass).ToString()); });
            menu.Items.Add(new ToolStripSeparator());
            var beacon=Item("导航悬浮条",delegate { ShowStrip(!strip.Visible); });
            menu.Items.Add("恢复普通窗口",null,delegate { Recover(); });
            menu.Items.Add("退出地图",null,delegate { exiting=true; form.Close(); });
            menu.Opening+=delegate {
                top.Checked=cfg.top||mini||pass; top.Enabled=!mini&&!pass;
                beacon.Checked=strip.Visible;
                compact.Checked=mini; through.Checked=pass;
                through.Enabled=pass || (bound[2] && (strip.Visible || form.Visible && form.WindowState!=FormWindowState.Minimized));
            };
            tray=new NotifyIcon { Icon=icon, Text="hyrule", ContextMenuStrip=menu };
            tray.DoubleClick+=delegate { Reveal(true); };
            settle.Tick+=delegate { settle.Stop(); Remember(); Save(); Push(); };
            form.StartPosition=FormStartPosition.Manual;
            Place(regular,Screen.PrimaryScreen,false);
            Style();
            form.FormClosing+=Closing;
            form.FormClosed+=Closed;
            form.Resize+=Moved;
            form.Move+=Moved;
            SystemEvents.DisplaySettingsChanged+=DisplaysChanged;
        }
        ToolStripMenuItem Item(string name,EventHandler cb) {
            var item=new ToolStripMenuItem(name,null,cb);
            menu.Items.Add(item);
            return item;
        }
        static int Limit(int value,int low,int high) { return Math.Max(low,Math.Min(value,high)); }
        static bool ValidKey(string key) {
            if (key=="") return true;
            if (String.IsNullOrEmpty(key) || key.Length>5) return false;
            string[] parts=key.Split(':'); int m,k;
            return parts.Length==2 && int.TryParse(parts[0],out m) && int.TryParse(parts[1],out k) &&
                (m==3||m==5||m==6||m==7) && (k>=48&&k<=57||k>=65&&k<=90||k>=112&&k<=135&&k!=123)
                && key==m+":"+k;
        }
        bool Bind(int i,string key) {
            if (String.IsNullOrEmpty(key)) return false;
            string[] parts=key.Split(':');
            return RegisterHotKey(Handle,HotkeyId+i,0x4000 | uint.Parse(parts[0]),uint.Parse(parts[1]));
        }
        string Rebind(int i,string key) {
            if (!ValidKey(key)) return "请使用组合键和字母、数字或功能键。";
            if (pass && i==2) return "请先关闭穿透再修改恢复键。";
            if (cfg.keys[i]==key && (bound[i]||key=="")) return "";
            for (int n=0;n<bound.Length;n++) if(n!=i && key!="" && cfg.keys[n]==key) return "这个组合键已经分配给另一项功能。";
            if (bound[i]) UnregisterHotKey(Handle,HotkeyId+i);
            bound[i]=Bind(i,key);
            if (!bound[i] && key!="") {
                bound[i]=Bind(i,cfg.keys[i]);
                return "组合键已被占用或系统不支持，请换一组。";
            }
            cfg.keys[i]=key;
            return "";
        }
        protected override void WndProc(ref Message m) {
            if(m.Msg==Hotkey && !disposed) {
                int i=m.WParam.ToInt32()-HotkeyId;
                if (i<0 || i>=bound.Length || !bound[i] || !form.Enabled) return;
                if(i>=3){Send(i==3?"atlas-prev":"atlas-next");return;}
                if(i==0) {
                    if(!form.Visible || form.WindowState==FormWindowState.Minimized) Reveal(false);
                    else HideMap();
                } else if(i==1) {
                    if(!form.Visible || form.WindowState==FormWindowState.Minimized) Reveal(false);
                    Apply("mini",(!mini).ToString());
                } else if(i==2 && (pass||strip.Visible||form.Visible&&form.WindowState!=FormWindowState.Minimized))
                    Apply("pass",(!pass).ToString());
                return;
            }
            base.WndProc(ref m);
        }
        void Place(Placement saved, Screen fallback, bool move) {
            Screen screen=(!move && saved!=null ? Screen.AllScreens.FirstOrDefault(s=>s.DeviceName==saved.device) : null) ?? fallback;
            var area=screen.WorkingArea;
            var scale=GetDpiForWindow(form.Handle)/96.0;
            Size min=mini ? new Size((int)(320*scale),(int)(240*scale)) : minimum;
            form.MinimumSize=new Size(Math.Min(min.Width,area.Width),Math.Min(min.Height,area.Height));
            if (saved==null) {
                Size size=mini ? new Size((int)(440*scale),(int)(340*scale)) : form.Size;
                int pad=(int)(20*scale);
                Point origin=mini ? new Point(area.Right-size.Width-pad,area.Top+pad)
                    : new Point(area.Left+(area.Width-size.Width)/2,area.Top+(area.Height-size.Height)/2);
                saved=new Placement(new Rectangle(origin,size),screen,false);
            }
            form.Bounds=Placement.Fit(area,form.MinimumSize,saved);
            if(!mini && saved.maximized) form.WindowState=FormWindowState.Maximized;
        }
        void Remember() {
            if(busy || disposed || form.WindowState==FormWindowState.Minimized) return;
            bool max=form.WindowState==FormWindowState.Maximized;
            var rect=max ? form.RestoreBounds : form.Bounds;
            if (rect.Width<1 || rect.Height<1) return;
            var placement=new Placement(rect,Screen.FromRectangle(rect),max);
            if(mini) { small=placement; smallScreens[placement.device]=placement; }
            else { regular=placement; regularScreens[placement.device]=placement; }
        }
        void Save() {
            if (disposed) return;
            if(!cfg.remember)cfg.strip=null;
            cfg.normal=cfg.remember?regular:null; cfg.compact=cfg.remember?small:null;
            cfg.normalScreens=cfg.remember?regularScreens:null;
            cfg.compactScreens=cfg.remember?smallScreens:null;
            string temp=file+"."+Guid.NewGuid().ToString("N")+".tmp";
            try {
                Directory.CreateDirectory(Path.GetDirectoryName(file));
                File.WriteAllText(temp,json.Serialize(cfg));
                if(File.Exists(file)) File.Replace(temp,file,null); else File.Move(temp,file);
                writeFailed=false;
            } catch {
                writeFailed=true;
                try { File.Delete(temp); } catch {}
            }
        }
        void Moved(object sender,EventArgs e) {
            if(disposed||busy) return;
            settle.Stop(); settle.Start();
        }
        void DisplaysChanged(object sender,EventArgs e) {
            if (disposed||form.IsDisposed) return;
            try {
                form.BeginInvoke(new Action(delegate {
                    if(disposed) return;
                    if(strip.Visible)PlaceStrip();
                    if(form.WindowState==FormWindowState.Minimized) return;
                    MoveTo(Screen.FromControl(form));
                }));
            } catch(InvalidOperationException) {}
        }
        void MoveTo(Screen target) {
            Remember();busy=true;
            try {
                form.WindowState=FormWindowState.Normal;
                Placement previous;
                (mini?smallScreens:regularScreens).TryGetValue(target.DeviceName,out previous);
                Place(previous??(mini?small:regular),target,true);
                Style();
            } finally {busy=false;}
            Remember();Save();Push();
        }
        void ToggleMini(bool on) {
            if (on==mini) return;
            Remember();busy=true;
            try {
                Screen screen=Screen.FromControl(form);
                form.WindowState=FormWindowState.Normal;
                form.MinimumSize=Size.Empty;
                mini=on;
                form.FormBorderStyle=on ? FormBorderStyle.None : FormBorderStyle.Sizable;
                Place(on ? small : regular,screen,false);
            } finally {busy=false;}
        }
        void RememberStrip() {
            if(!strip.Visible)return;
            cfg.strip=new Placement(strip.Bounds,Screen.FromControl(strip),false);
        }
        void PlaceStrip() {
            Screen dest=cfg.strip==null?null:Screen.AllScreens.FirstOrDefault(s=>s.DeviceName==cfg.strip.device);
            if(dest==null) dest=Screen.PrimaryScreen;
            var area=dest.WorkingArea;
            strip.Location=area.Location;
            double scale=GetDpiForWindow(strip.Handle)/96.0;
            Size size=new Size((int)(400*scale),(int)(80*scale));
            var pos=cfg.strip??new Placement(new Rectangle(area.Left+(area.Width-size.Width)/2,area.Top+(int)(32*scale),size.Width,size.Height),dest,false);
            var rect=Placement.Fit(area,size,pos);
            strip.Bounds=new Rectangle(rect.Location,size);
        }
        void ShowStrip(bool show) {
            if(show && !strip.Visible) {
                PlaceStrip();
                lastData=DateTime.UtcNow;
                strip.UpdateData(japanese?new[]{"お宝ナビ","—","目的地を選んでください","-1"}:english?new[]{"Navigation","—","Select a destination","-1"}:new[]{"寻宝导航","—","请在地图上选择目标","-1"});
                StripStyle();
                strip.Show();pulse.Start();
            } else if(!show) {
                if(!cfg.marker&&!voiceEnabled)pulse.Stop();
                RememberStrip();strip.Hide();Save();
                if(!form.Visible&&!testing) Reveal(true);
            }
            Push();
        }
        void StripStyle(){
            SetAppearance(strip,true,testing?0:Math.Max(55,cfg.opacity),pass);
            SetStyle(strip.Handle,Ext,GetStyle(strip.Handle,Ext)|NoActivate);
        }
        void Style() {
            if(strip.Visible)StripStyle();
            // Keep automated test forms invisible, including during changes to layered styles.
            SetAppearance(form,cfg.top||mini||pass,testing?0:cfg.opacity,pass);
            tray.Visible=!testing;
        }
        public static void SetAppearance(Form form,bool topmost,int opacity,bool pass) {
            int alpha=(int)Math.Round(Limit(opacity,0,100)*255.0/100);
            var hwnd=form.Handle;
            form.TopMost=topmost;
            form.Opacity=alpha/255.0;
            int style=GetStyle(hwnd,Ext) & ~(Transparent|NoActivate|Layered);
            if(alpha<255 || pass) style|=Layered;
            if(pass) style|=Transparent|NoActivate;
            SetStyle(hwnd,Ext,style);
            if((style&Layered)!=0) SetLayeredWindowAttributes(hwnd,0,(byte)alpha,2);
            SetWindowPos(hwnd,IntPtr.Zero,0,0,0,0,0x37);
        }
        void HideMap() {
            Remember(); Save();
            form.Hide();
            Push();
        }
        void Reveal(bool activate) {
            if(activate) pass=false;
            if(form.WindowState==FormWindowState.Minimized) form.WindowState=FormWindowState.Normal;
            Style();
            if(!form.Visible) {
                int old=GetStyle(form.Handle,Ext);
                if(!activate) SetStyle(form.Handle,Ext,old|NoActivate);
                form.Show();
                if(!activate) SetStyle(form.Handle,Ext,old);
            }
            if(!Screen.AllScreens.Any(s=>s.WorkingArea.IntersectsWith(form.Bounds))) MoveTo(Screen.PrimaryScreen);
            if(activate && !testing) form.Activate();
            else SetWindowPos(form.Handle,form.TopMost?new IntPtr(-1):IntPtr.Zero,0,0,0,0,0x13);
            Push();
        }
        void Recover() {
            pass=false; cfg.top=false; cfg.opacity=100;
            if(strip.Visible) ShowStrip(false);
            ToggleMini(false);
            Reveal(true); Remember(); Save(); Push();
        }
        public void ExitForUpdate() {
            form.BeginInvoke(new Action(delegate { Remember(); Save(); exiting=true; form.Close(); }));
        }
        void Closing(object sender,FormClosingEventArgs e) {
            if(exiting || disposed) return;
            Remember(); Save();
            if(cfg.tray && e.CloseReason==CloseReason.UserClosing) {
                e.Cancel=true;
                if(strip.Visible) ShowStrip(false);
                HideMap();
            }
        }
        void Closed(object sender,FormClosedEventArgs e) { Dispose(); }
        string State(string warning) {
            Screen current=Screen.FromControl(form);
            var screens=Screen.AllScreens.OrderBy(s=>s.DeviceName).Select((screen,index)=>new {
                id=screen.DeviceName, label="显示器 "+DisplayNumber(screen,index)+(screen.Primary?" · 主屏":"")+"　"+screen.Bounds.Width+" × "+screen.Bounds.Height
            }).ToArray();
            return json.Serialize(new {
                rev=revision,beacon=strip.Visible,marker=cfg.marker,top=cfg.top,pinned=form.TopMost,opacity=cfg.opacity,mini=mini,pass=pass,
                remember=cfg.remember,tray=cfg.tray,keys=cfg.keys,bound=bound,
                flight=cfg.flight,wheel=cfg.wheel,inertia=cfg.inertia,smooth=cfg.smooth,speed=cfg.speed,
                screen=current.DeviceName,screens=screens,visible=form.Visible,width=form.Width,height=form.Height,
                warning=writeFailed?"无法保存窗口设置，本次变更仅在当前运行生效。":warning
            });
        }
        static int DisplayNumber(Screen screen,int index) {
            int n;
            string name=screen.DeviceName.Split('\\').Last();
            return name.StartsWith("DISPLAY") && int.TryParse(name.Substring(7),out n) ? n : index+1;
        }
        void Send(string message) {
            try { publish(message); } catch(InvalidOperationException) {}
        }
        void Push() {
            if (disposed) return;
            revision++;
            try { publish(State("")); } catch(InvalidOperationException) {}
        }
        string Apply(string key,string value) {
            string error="";
            bool toggle=String.Equals(value,"true",StringComparison.OrdinalIgnoreCase);
            int number;
            switch(key) {
                case "read": return State("");
                case "beacon": ShowStrip(toggle);return State("");
                case "marker": ToggleMarker(toggle);break;
                case "beaconData":
                    if(strip.Visible) {
                        var data=json.Deserialize<object[]>(value);
                        strip.UpdateData(data.Select(x=>x.ToString()).ToArray());
                        lastData=DateTime.UtcNow;
                    }
                    return "{}";
                case "top": cfg.top=toggle; break;
                case "mini": ToggleMini(toggle); break;
                case "pass":
                    if(toggle && !bound[2]) return State("请先在快捷键页启用可用的穿透恢复键。");
                    pass=toggle;
                    break;
                case "tray": cfg.tray=toggle; break;
                case "remember": cfg.remember=toggle; break;
                case "opacity":
                    if(!int.TryParse(value,out number)||number<20||number>100) return State("透明度超出范围。");
                    cfg.opacity=number; break;
                case "screen":
                    var target=Screen.AllScreens.FirstOrDefault(s=>s.DeviceName==value);
                    if(target==null) return State("该显示器已断开。");
                    MoveTo(target);return State("");
                case "center":
                    var monitor=Screen.FromControl(form);
                    form.WindowState=FormWindowState.Normal;
                    var r=monitor.WorkingArea;
                    form.Location=new Point(r.Left+(r.Width-form.Width)/2,r.Top+(r.Height-form.Height)/2);
                    break;
                case "drag": case "resize":
                    if(mini&&!pass) {
                        ReleaseCapture();
                        PostMessage(form.Handle,0xA1,new IntPtr(key=="drag"?2:17),IntPtr.Zero);
                    }
                    return State("");
                case "key0": case "key1": case "key2": case "key3": case "key4":
                    error=Rebind(key[3]-'0',value);
                    break;
                case "flight": cfg.flight=toggle;break;
                case "wheel": cfg.wheel=toggle;break;
                case "inertia": cfg.inertia=toggle;break;
                case "smooth": cfg.smooth=toggle;break;
                case "speed":
                    if(!int.TryParse(value,out number)||number<50||number>200) return State("动画速度超出范围。");
                    cfg.speed=number;break;
                case "resetMotion": cfg.flight=cfg.wheel=cfg.inertia=cfg.smooth=true;cfg.speed=100;break;
                case "recover": Recover();return State("");
                default: return State("无法识别的窗口操作。");
            }
            if(key=="top"||key=="mini"||key=="pass"||key=="opacity")Style();
            Remember();
            if(key=="opacity"||key=="speed") Moved(null,null);
            else Save();
            Push();
            return State(error);
        }
        public string Command(string key,string value) {
            if(disposed || form.IsDisposed) return "{}";
            if (form.InvokeRequired)
                return (string)form.Invoke(new Func<string>(delegate { return Apply(key,value); }));
            return Apply(key,value);
        }
        public void Dispose() {
            if(disposed) return;
            disposed=true;
            SystemEvents.DisplaySettingsChanged-=DisplaysChanged;
            form.FormClosing-=Closing; form.FormClosed-=Closed;
            form.Move-=Moved; form.Resize-=Moved;
            settle.Stop(); settle.Dispose();
            pulse.Stop();pulse.Dispose();strip.Dispose();marker.Dispose();captions.Dispose();voiceSensor.Dispose();
            tray.Visible=false;tray.Dispose();menu.Dispose();icon.Dispose();
            if(uiFont!=null)uiFont.Dispose();
            faces.Dispose();
            if(localFace!=null)RemoveFontResourceEx(localFace,PrivateFont,IntPtr.Zero);
            for(int i=0;i<bound.Length;i++) if(bound[i]) UnregisterHotKey(Handle,HotkeyId+i);
            DestroyHandle();
        }
    }
}
