using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Win32;
using System.Collections.Generic;
[assembly: AssemblyTitle("Siri Setup")]
[assembly: AssemblyProduct("Siri for Windows")]
[assembly: AssemblyCompany("Sanjai1312")]
[assembly: AssemblyVersion("1.0.0.0")]

sealed class Setup : Form {
    const string AppName = "Siri for Windows";
    const string Key = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\Sanjai1312.Siri";
    static string Local = Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData);
    static string Root = Path.Combine(Local, "Programs", "Siri Assistant");
    static string Home = Path.Combine(Local,"NOVA");
    static string Current { get {return Path.Combine(Root,"current");} }
    static string Exe { get {return Path.Combine(Current,@"runtime\pythonw.exe");} }
    static string MainFile { get {return Path.Combine(Current,@"app\main.py");} }
    static string Marker { get {return Path.Combine(Root,".siri-install");} }
    static string Log { get {return Path.Combine(Home,"setup.log");} }
    static string Shortcut(Environment.SpecialFolder folder) {
        return Path.Combine(Environment.GetFolderPath(folder), AppName + ".lnk");
    }

    readonly CheckBox seven=new CheckBox(), twelve=new CheckBox(), gpu=new CheckBox(), vision=new CheckBox(), desktop=new CheckBox();
    readonly Label status=new Label(), amount=new Label();
    readonly Button action=new Button(), browse=new Button();
    readonly TextBox path=new TextBox();
    readonly ProgressBar progress=new ProgressBar();
    readonly Color mint=Color.FromArgb(114,227,210), bg=Color.FromArgb(11,16,28), muted=Color.FromArgb(181,199,225);
    bool busy,finished;
    volatile bool stopping;
    volatile string cancelFile;

    void Add(Control control, string text, int x,int y,int w,int h) {
        control.Text=text; control.SetBounds(x,y,w,h);
        Controls.Add(control);
    }
    void Caption(string value,int top,int size,Color color) {
        var label=new Label {Font=new Font("Segoe UI",size,FontStyle.Bold),ForeColor=color};
        Add(label,value,28,top,536,size*2+11);
    }
    void Choice(CheckBox box,string value,int top,bool selected) {
        Add(box,value,30,top,535,29);
        box.Checked=selected;box.CheckedChanged+=delegate{ UpdateSize(); };
    }
    void UpdateSize() {
        int mb=2730+(seven.Checked?4684:0)+(twelve.Checked?7478:0)+(vision.Checked?546:0)+(gpu.Checked?32:0);
        amount.Text=String.Format("About {0:0.0} GB to download   /   Allow {1:0.0} GB of free space",mb/1000.0,mb/1000.0+2.0);
        path.Enabled=browse.Enabled=!busy&&!finished&&(seven.Checked||twelve.Checked);
    }
    Setup() {
        Text="Siri Setup  /  1.0.0";
        Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        Font=new Font("Segoe UI",10); ForeColor=Color.White; BackColor=bg;
        AutoScaleMode=AutoScaleMode.Dpi; AutoScaleDimensions=new SizeF(96,96);
        FormBorderStyle=FormBorderStyle.FixedDialog; MaximizeBox=false;
        StartPosition=FormStartPosition.CenterScreen;
        ClientSize=new Size(600,584);
        Caption("SIRI     /     WINDOWS   x64",22,10,mint);
        Caption("Choose your local models",50,20,Color.White);
        Add(new Label{ForeColor=muted},"Includes Qwen2.5 3B, offline English voice and a private Python runtime.\nSetup downloads the files you select. No administrator access required.",30,101,545,53);
        Choice(seven,"Qwen2.5 7B    ·    Balanced chat and coding    +4.68 GB",155,false);
        Choice(twelve,"Mistral NeMo 12B    ·    Hard problems    +7.48 GB",187,false);
        Add(new Label{ForeColor=muted},"Choose both for automatic switching. Only one model runs at a time.",30,221,540,24);
        Caption("7B AND 12B DOWNLOAD FOLDER",257,9,mint);
        Add(path,Path.Combine(Home,"models"),30,283,427,32);
        path.ReadOnly=true;
        Add(browse,"Browse...",467,281,100,30);
        browse.FlatStyle=FlatStyle.Flat;
        browse.Click+=delegate{
            using(var picker=new FolderBrowserDialog()){
                picker.Description="Choose a folder for the optional 7B and 12B models";
                if(picker.ShowDialog()==DialogResult.OK)path.Text=picker.SelectedPath;
            }
        };
        Choice(vision,"Screen understanding with SmolVLM    +546 MB",324,true);
        Choice(gpu,"GPU acceleration for Vulkan-compatible graphics    +32 MB",353,false);
        Choice(desktop,"Create a desktop shortcut",382,true);
        Add(amount,"",30,426,540,23);amount.ForeColor=mint;
        Add(progress,"",30,455,538,8);
        Add(status,"Apps and settings are installed for this Windows account only.",30,475,538,35);
        status.ForeColor=muted;status.AutoEllipsis=true;
        Add(action,"Install Siri",390,522,178,42);
        action.BackColor=mint;action.ForeColor=bg;action.FlatStyle=FlatStyle.Flat;
        action.Font=new Font("Segoe UI",11,FontStyle.Bold);
        action.Click+=Start;AcceptButton=action;
        var link=new LinkLabel{LinkColor=muted,ActiveLinkColor=mint,VisitedLinkColor=muted};
        Add(link,"Download details and licenses",30,535,290,26);
        link.LinkClicked+=delegate{Process.Start("https://github.com/Sanjai1312/Siri-An_productivity_assistant/blob/main/installer/README.md");};
        FormClosing+=delegate(object sender, FormClosingEventArgs e) {
            if (!busy)return;
            e.Cancel=true;
            if(progress.Value>=93||stopping)return;
            if(MessageBox.Show("Stop downloading after the current operation? You can resume by running setup again.",Text,MessageBoxButtons.YesNo)==DialogResult.Yes){
                stopping=true; status.Text="Pausing setup...";
                var file=cancelFile;
                if(file!=null&&File.Exists(file)==false&&Directory.Exists(Path.GetDirectoryName(file)))
                    try { File.WriteAllText(file,"stop"); } catch(IOException) {}
            }
        };
        UpdateSize();
    }
    static string Quote(string s){return "\""+s.TrimEnd('\\')+(s.EndsWith("\\")?"\\\\":"")+"\"";}
    static bool Running(){
        Mutex m;
        if(!Mutex.TryOpenExisting(@"Local\NOVA.Desktop.Assistant.v1",out m))return false;
        m.Close();return true;
    }
    void Start(object sender,EventArgs e){
        if(finished){Process.Start(new ProcessStartInfo(Exe,Quote(MainFile)){WorkingDirectory=Path.GetDirectoryName(MainFile)});Close();return;}
        if(Running()){ MessageBox.Show("Choose Quit Siri in the notification area, then try again.");return;}
        var options=new List<string>();
        if(seven.Checked)options.Add("7b");if(twelve.Checked)options.Add("12b");
        if(vision.Checked)options.Add("vision");if(gpu.Checked)options.Add("gpu");
        string models=path.Text;
        bool shortcut=desktop.Checked;
        stopping=false;busy=true;action.Enabled=false;action.Text="Installing...";
        foreach(Control c in Controls)if(c is CheckBox)c.Enabled=false;
        UpdateSize();
        var worker=new Thread(delegate(){
            string failure=null;
            try{Install(models,String.Join(" ",options),shortcut,false);}
            catch(Exception ex){failure=ex.Message;}
            BeginInvoke(new Action(delegate(){
                busy=false;finished=failure==null;action.Enabled=true;
                action.Text=finished?"Launch Siri":"Try again";
                if(finished){progress.Value=100;status.Text="Siri is ready. You can also open it from the Start menu.";}
                else{
                    foreach(Control c in Controls)if(c is CheckBox)c.Enabled=true;
                    status.Text="Setup stopped. Verified downloads are kept for retry.";
                    if(!stopping)MessageBox.Show(failure+"\n\nSetup log: "+Log,Text,MessageBoxButtons.OK,MessageBoxIcon.Warning);
                }
                UpdateSize();
            }));
        });
        worker.SetApartmentState(ApartmentState.STA);worker.Start();
    }
    static void MakeLink(string file){
        dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        dynamic link=shell.CreateShortcut(file);
        link.TargetPath=Exe;link.Arguments=Quote(MainFile);
        link.WorkingDirectory=Path.GetDirectoryName(MainFile);
        link.IconLocation=Path.Combine(Current,@"app\Siri.ico")+",0";
        link.Description=AppName;link.Save();
    }
    void Install(string models,string choices,bool shortcut,bool test){
        if(Directory.Exists(Root)&&!File.Exists(Marker)&&Directory.GetFileSystemEntries(Root).Length>0)
            throw new IOException("Install folder already in use: "+Root);
        Directory.CreateDirectory(Root);
        File.WriteAllText(Marker,"Sanjai1312.Siri");
        Directory.CreateDirectory(Home);
        var temp=Directory.CreateDirectory(Path.Combine(Path.GetTempPath(),"Siri-"+Guid.NewGuid().ToString("N")));
        try{
            using(var zip=new ZipArchive(Assembly.GetExecutingAssembly().GetManifestResourceStream("payload")))
                zip.ExtractToDirectory(temp.FullName);
            cancelFile=Path.Combine(temp.FullName,"cancel");
            if(stopping)throw new OperationCanceledException();
            var start=new ProcessStartInfo(Path.Combine(temp.FullName,@"runtime\python.exe"),
                "-u provision.py "+Quote(Root)+" "+Quote(Home)+" "+Quote(models)+" "+choices){
                WorkingDirectory=temp.FullName,UseShellExecute=false,CreateNoWindow=true,
                RedirectStandardOutput=true,RedirectStandardError=true,
                StandardOutputEncoding=System.Text.Encoding.UTF8,StandardErrorEncoding=System.Text.Encoding.UTF8
            };
            start.EnvironmentVariables["NOVA_HOME"]=Home;
            using(var proc=Process.Start(start))
            using(var log=new StreamWriter(Log,false)){
                var errors=proc.StandardError.ReadToEndAsync();
                string line;
                while((line=proc.StandardOutput.ReadLine())!=null){
                    log.WriteLine(line);log.Flush();
                    string[] fields=line.Split(new[]{'|'},2);
                    int n;
                    if(!test&&fields.Length==2&&int.TryParse(fields[0],out n)){
                        BeginInvoke(new Action(delegate{progress.Value=n;status.Text=fields[1];}));
                    }
                }
                proc.WaitForExit();
                string error=errors.Result.Trim();
                log.WriteLine(error);
                if(proc.ExitCode!=0)throw new IOException(error.Length==0?"Runtime setup failed.":error.Substring(error.LastIndexOf('\n')+1));
            }
            if(test){MakeLink(Path.Combine(Root,"Test.lnk"));return;}
            string setup=Path.Combine(Home,@"setup-cache\SiriSetup.exe");
            if(!String.Equals(Application.ExecutablePath,setup,StringComparison.OrdinalIgnoreCase))
                File.Copy(Application.ExecutablePath,setup,true);
            using(var k=Registry.CurrentUser.CreateSubKey(Key)){
                k.SetValue("DisplayName",AppName);k.SetValue("DisplayVersion","1.0.0");
                k.SetValue("Publisher","Sanjai1312");k.SetValue("InstallLocation",Current);
                k.SetValue("DisplayIcon",Path.Combine(Current,@"app\Siri.ico"));
                k.SetValue("UninstallString",Quote(setup)+" /uninstall");
                k.SetValue("ModifyPath",Quote(setup));
            }
            MakeLink(Shortcut(Environment.SpecialFolder.Programs));
            if(shortcut)MakeLink(Shortcut(Environment.SpecialFolder.DesktopDirectory));
        }
        finally{cancelFile=null;try{temp.Delete(true);}catch(IOException){}}
    }
    static void Uninstall(){
        if(Running()){MessageBox.Show("Quit Siri from the tray before uninstalling.");return;}
        if(!File.Exists(Marker)||File.ReadAllText(Marker)!="Sanjai1312.Siri")return;
        if(MessageBox.Show("Remove Siri and its private runtime?\n\nYour chats, settings and downloaded models will remain in "+Home+" and any custom model folder.",AppName,MessageBoxButtons.YesNo)!=DialogResult.Yes)return;
        dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        foreach(string link in new[]{Shortcut(Environment.SpecialFolder.DesktopDirectory),Shortcut(Environment.SpecialFolder.Programs),Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Startup),"Siri.lnk")}){
            if(File.Exists(link)&&String.Equals((string)shell.CreateShortcut(link).TargetPath,Exe,StringComparison.OrdinalIgnoreCase)) File.Delete(link);
        }
        foreach(string name in new[]{"current","pending","previous"}){
            string folder=Path.Combine(Root,name);
            if(Directory.Exists(folder)&&(File.GetAttributes(folder)&FileAttributes.ReparsePoint)==0)Directory.Delete(folder,true);
        }
        Registry.CurrentUser.DeleteSubKeyTree(Key,false);
    }
    [STAThread]
    static int Main(string[] args){
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        bool test=args.Length==1&&args[0]=="/verify";
        try{
            using(var mutex=new Mutex(false,@"Local\Sanjai1312.Siri.Setup")){
                if(!mutex.WaitOne(0)){MessageBox.Show("Setup is already running.");return 1;}
                if(test){
                    Root=Path.Combine(Path.GetDirectoryName(Application.ExecutablePath),"SiriSetupTest","program");
                    Home=Path.Combine(Path.GetDirectoryName(Root),"profile");
                    using(var w=new Setup()){
                        w.StartPosition=FormStartPosition.Manual;
                        w.Location=new Point(-15000,-15000);w.ShowInTaskbar=false;
                        w.Show();Application.DoEvents();
                        using(var image=new Bitmap(w.Width,w.Height)){
                            w.DrawToBitmap(image,new Rectangle(Point.Empty,w.Size));
                            image.Save(Path.Combine(Path.GetDirectoryName(Application.ExecutablePath),"setup-preview.png"));
                        }
                        w.Hide();
                        w.Install(Path.Combine(Home,"models"),"7b 12b vision gpu",false,true);
                    }
                }
                else if(args.Length==1&&args[0]=="/uninstall")Uninstall();
                else Application.Run(new Setup());
            }
            return 0;
        }
        catch(Exception ex){
            if(test)File.WriteAllText(Path.Combine(Path.GetDirectoryName(Application.ExecutablePath),"verify-error.txt"),ex.ToString());
            else MessageBox.Show(ex.Message,AppName,MessageBoxButtons.OK,MessageBoxIcon.Error);
            return 1;
        }
    }
}
