using System;
using System.IO;
using System.IO.MemoryMappedFiles;
using System.Diagnostics;
using System.Drawing;
using System.Windows.Forms;
using System.Runtime.InteropServices;
using Windows.Graphics.Capture;
using Windows.Graphics.DirectX.Direct3D11;
using P=System.IntPtr;

[ComVisible(true),Guid("41D949AB-9862-444A-80F6-C261334DA5EB"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface Callback { [PreserveSig] int ActivateCompleted(P op); }
[ComVisible(true),Guid("94ea2b94-e9cc-49e0-c0ff-ee64ca8f5b90"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
public interface Agile {}
public class Completion:Callback,Agile {
 public P client;
 public int hr;
 public volatile bool ready;
 delegate int Result(P op,out int hr,out P client);
 public int ActivateCompleted(P op){
 int code=FRCS.F<Result>(op,3)(op,out hr,out client);
 if(code<0)hr=code;
 ready=true;return 0;}
}
unsafe class FRCS:Form {
 public static T F<T>(P p,int i){return (T)(object)Marshal.GetDelegateForFunctionPointer(Marshal.ReadIntPtr(Marshal.ReadIntPtr(p),8*i),typeof(T));}
 static void Check(int hr){Marshal.ThrowExceptionForHR(hr);}
 [DllImport("Mmdevapi.dll",CharSet=CharSet.Unicode,ExactSpelling=true)]
 static extern int ActivateAudioInterfaceAsync(string path,ref Guid iid,P args,[MarshalAs(UnmanagedType.Interface)] Callback cb,out P op);
 delegate int Init(P p,int mode,uint flags,long duration,long period,P fmt,P session);
 delegate int Service(P p,ref Guid iid,out P obj);
 delegate int StartAudio(P p);
 delegate int Get(P p,out P data,out int frames,out int flags,out long pos,out long stamp);
 delegate int Release(P p,int n);
 Completion cb=new Completion();
 P audio,op;
 void BeginAudio(int pid){
 int* param=stackalloc int[3];param[0]=1;param[1]=pid;param[2]=0;
 long* blob=stackalloc long[3];blob[0]=65;blob[1]=12;blob[2]=(long)param;
 Guid g=new Guid("1CB9AD4C-DBFA-4c32-B178-C2F568A703B2");
 Check(ActivateAudioInterfaceAsync(@"VAD\Process_Loopback",ref g,(P)blob,cb,out op));}
 void OpenAudio(){
 Log("audio init");Check(cb.hr);P c=cb.client;
 int* fmt=stackalloc int[5];fmt[0]=0x20001;fmt[1]=48000;fmt[2]=192000;fmt[3]=0x100004;fmt[4]=0;
 Check(F<Init>(c,3)(c,0,0x80020000,2000000,0,(P)fmt,P.Zero));
 Guid g=new Guid("C8ADBD64-E71E-48a0-A4DE-185C395CD317");
 Check(F<Service>(c,14)(c,ref g,out audio));Log("audio start");Check(F<StartAudio>(c,10)(c));}
 Direct3D11CaptureFramePool pool;
 GraphicsCaptureSession session;
 [DllImport("combase.dll")]static extern int WindowsCreateString([MarshalAs(UnmanagedType.LPWStr)]string s,int n,out P h);
 [DllImport("combase.dll")]static extern int RoGetActivationFactory(P h,ref Guid g,out P f);
 [DllImport("d3d11.dll")]static extern int D3D11CreateDevice(P a,int type,P sw,int flags,P levels,int count,int sdk,out P d,out int level,out P context);
 [DllImport("d3d11.dll")]static extern int CreateDirect3D11DeviceFromDXGIDevice(P dx,out P d);
 delegate int Window(P f,P hwnd,ref Guid g,out P item);
 delegate int Interface(P f,ref Guid g,out P obj);
 delegate void Desc(P texture,int* desc);
 delegate int Texture(P dev,int* desc,P initial,out P tex);
 delegate void Copy(P ctx,P dst,P src);
 delegate int Map(P ctx,P tex,int sub,int mode,int flags,out Padded data);
 struct Padded {public P bytes;public int pitch,depth;}
 delegate void Unmap(P ctx,P tex,int sub);
 P dev,ctx,stage;
 IDirect3DDevice device;
 int w,h;
 void Video(P hwnd){
 string name="Windows.Graphics.Capture.GraphicsCaptureItem";
 P str,fac,obj,dx,rt;int level;
 Check(WindowsCreateString(name,name.Length,out str));
 Guid g=new Guid("3628E81B-3CAC-4C60-B7F4-23CE0E0C3356");
 Check(RoGetActivationFactory(str,ref g,out fac));
 g=new Guid("79C3F95B-31F7-4EC2-A464-632EF5D30760");
 Check(F<Window>(fac,3)(fac,hwnd,ref g,out obj));
 var item=(GraphicsCaptureItem)Marshal.GetObjectForIUnknown(obj);
 Check(D3D11CreateDevice(P.Zero,1,P.Zero,32,P.Zero,0,7,out dev,out level,out ctx));
 g=new Guid("54ec77fa-1377-44e6-8c32-88fd5f44c84c");
 Check(Marshal.QueryInterface(dev,ref g,out dx));
 Check(CreateDirect3D11DeviceFromDXGIDevice(dx,out rt));
 device=(IDirect3DDevice)Marshal.GetObjectForIUnknown(rt);
 pool=Direct3D11CaptureFramePool.CreateFreeThreaded(device,Windows.Graphics.DirectX.DirectXPixelFormat.B8G8R8A8UIntNormalized,2,item.Size);
 session=pool.CreateCaptureSession(item);session.StartCapture();}
 Bitmap ReadFrame(IDirect3DSurface surface){
 P u=Marshal.GetIUnknownForObject(surface),a,t;
 Guid g=new Guid("A9B3D012-3DF2-4EE3-B8D1-8695F457D3C1");
 Check(Marshal.QueryInterface(u,ref g,out a));Marshal.Release(u);
 g=new Guid("6f15aaf2-d208-4e89-9ab4-489535d34f9c");
 Check(F<Interface>(a,3)(a,ref g,out t));Marshal.Release(a);
 int* d=stackalloc int[11];F<Desc>(t,10)(t,d);
 if(w!=d[0]||h!=d[1]){
 if(stage!=P.Zero)Marshal.Release(stage);
 w=d[0];h=d[1];d[7]=3;d[8]=0;d[9]=0x20000;d[10]=0;
 Check(F<Texture>(dev,5)(dev,d,P.Zero,out stage));}
 F<Copy>(ctx,47)(ctx,stage,t);Marshal.Release(t);
 Padded m;Check(F<Map>(ctx,14)(ctx,stage,0,1,0,out m));
 try{using(var b=new Bitmap(w,h,m.pitch,System.Drawing.Imaging.PixelFormat.Format32bppRgb,m.bytes))
 return new Bitmap(b,640,Math.Max(1,640*h/w));}
 finally{F<Unmap>(ctx,15)(ctx,stage,0);}}
 MemoryMappedFile file;
 MemoryMappedViewAccessor feed;
 int packets,frames,peak,maxPeak,gaps,bad,changes,lastHash;
 long videoTime,audioTime;
 byte[] pcm=new byte[65536];
 void Drain(){
 for(int batch=0;batch<24;batch++){
 P data;int n,flags;long pos,stamp;
 int hr=F<Get>(audio,3)(audio,out data,out n,out flags,out pos,out stamp);
 Check(hr);if(hr!=0||n==0)return;
 int len=n*4;
 if((flags&2)!=0)Array.Clear(pcm,0,len);else Marshal.Copy(data,pcm,0,len);
 Check(F<Release>(audio,4)(audio,n));
 if((flags&1)!=0)gaps++;if((flags&4)!=0)bad++;
 for(int i=0;i<len;i+=2)peak=Math.Max(peak,Math.Abs((int)BitConverter.ToInt16(pcm,i)));
 maxPeak=Math.Max(peak,maxPeak);
 audioTime=stamp+n*10000000L/48000;
 long off=1048576+(packets%128)*65568;
 feed.Write(off,0);feed.Write(off+8,stamp);feed.Write(off+16,len);feed.Write(off+20,flags);
 feed.WriteArray(off+32,pcm,0,len);System.Threading.Thread.MemoryBarrier();
 feed.Write(off,++packets);feed.Write(0,packets);
 }}
 PictureBox view=new PictureBox{Dock=DockStyle.Fill,SizeMode=PictureBoxSizeMode.Zoom};
 Label info=new Label{Dock=DockStyle.Bottom,Height=78,Padding=new Padding(10)};
 ProgressBar meter=new ProgressBar{Dock=DockStyle.Bottom,Maximum=32768};
 Process game;P hwnd;
 Timer timer=new Timer{Interval=15};
 Stopwatch clock=Stopwatch.StartNew();
 long next,report;
 static bool test;
 static void Log(string s){if(test)File.AppendAllText("test.log",s+Environment.NewLine);}
 void Tick(){
 if(game.HasExited){Close();return;}
 if(audio==P.Zero && cb.ready)OpenAudio();
 peak=0;if(audio!=P.Zero)Drain();
 meter.Value=Math.Max(peak,meter.Value*8/10);
 if(clock.ElapsedMilliseconds>=next){
 next=clock.ElapsedMilliseconds+50;
 var first=pool.TryGetNextFrame();var newer=pool.TryGetNextFrame();if(newer!=null&&first!=null)first.Dispose();using(var frame=newer??first){
 if(frame!=null){
 var size=frame.ContentSize;
 if(size.Width>0&&size.Height>0){
 if(size.Width!=frame.Surface.Description.Width||size.Height!=frame.Surface.Description.Height){
 frame.Dispose();pool.Recreate(device,Windows.Graphics.DirectX.DirectXPixelFormat.B8G8R8A8UIntNormalized,2,size);return;}
 videoTime=frame.SystemRelativeTime.Ticks;
 var image=ReadFrame(frame.Surface);
 var old=view.Image;view.Image=image;if(old!=null)old.Dispose();
 using(var stream=new MemoryStream()){
 image.Save(stream,System.Drawing.Imaging.ImageFormat.Jpeg);
 int len=(int)stream.Length;if(len>1048512)throw new Exception("Frame exceeds feed capacity");
 byte[] bytes=stream.GetBuffer();int hash=len;
 for(int j=0;j<len;j+=97)hash=unchecked(hash*31+bytes[j]);
 if(hash!=lastHash)changes++;lastHash=hash;
 feed.Write(4,0);feed.Write(8,videoTime);feed.Write(16,len);feed.WriteArray(64,bytes,0,len);
 System.Threading.Thread.MemoryBarrier();feed.Write(4,++frames);}
 }} }}
 if(clock.ElapsedMilliseconds>=report){
 report=clock.ElapsedMilliseconds+1000;
 info.Text=String.Format("Video {0} frames   {1} changes   |   Audio {2} packets   peak {3}/32768   gaps {4}   clock errors {5}\nAudio end minus video: {6} ms   |   Local feed  FRCS.v2   |   Close to stop",frames,changes,packets,maxPeak,gaps,bad,packets==0||frames==0?"--":((audioTime-videoTime)/10000).ToString());
 Log(info.Text);maxPeak=0;}
 if(test&&clock.ElapsedMilliseconds>8000)Close();}
 protected override bool ShowWithoutActivation {get{return true;}} void Run(){
 foreach(var p in Process.GetProcessesByName("hl"))
 if(p.MainWindowTitle.StartsWith("Counter-Strike",StringComparison.OrdinalIgnoreCase)&&p.MainWindowHandle!=P.Zero){
 if(game!=null)throw new Exception("Multiple Counter-Strike windows");game=p;}
 if(game==null)throw new Exception("Open Counter-Strike 1.6 in windowed mode first.");
 hwnd=game.MainWindowHandle;
 Text="FRCS   /   Counter-Strike   /   PID "+game.Id;
 ClientSize=new Size(680,520);BackColor=Color.FromArgb(18,26,36);ForeColor=Color.White;
 Controls.Add(view);Controls.Add(meter);Controls.Add(info);
 file=MemoryMappedFile.CreateNew(@"Local\FRCS.v2",1048576+128*65568);
 feed=file.CreateViewAccessor();
 Log(Text);BeginAudio(game.Id);Video(hwnd);
 timer.Tick+=delegate{try{Tick();}catch(Exception e){timer.Stop();Error(e);Close();}};
 timer.Start();Application.Run(this);}
 static void Error(Exception e){if(test)Log(e.ToString());else MessageBox.Show(e.Message,"FRCS");}
 [STAThread]static void Main(string[] args){
 test=args.Length>0;if(test)new System.Threading.Thread(delegate(){System.Threading.Thread.Sleep(12000);Environment.Exit(2);}).Start();Application.EnableVisualStyles();
 try{new FRCS().Run();}catch(Exception e){Error(e);}
 Environment.Exit(0);}
}
