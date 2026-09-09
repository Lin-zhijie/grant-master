/* Windows 启动器：使用参数数组调用 WSL，成功且地址有效时才打开浏览器。
 * --check 只核对连接，不向桌面发起打开动作。
 */
const path=require('node:path');
const {execFileSync,spawn}=require('node:child_process');
const root=path.resolve(__dirname,'..');
const wsl=root.match(/^\\\\wsl(?:\.localhost|\$)\\([^\\]+)(.*)$/i);
let command,args;
if(wsl){
  command='wsl.exe';
  const script=wsl[2].replaceAll('\\','/')+'/workbench/launch.py';
  args=['-d',wsl[1],'--exec','python3',script,'--no-browser','--url-only'];
}else{
  command='python';args=[path.join(root,'workbench/launch.py'),'--no-browser','--url-only'];
}
try{
  // 只解析成功进程的标准输出，WSL 诊断不能被当作系统启动目标。
  const output=execFileSync(command,args,{encoding:'utf8',windowsHide:true,stdio:['ignore','pipe','pipe']});
  const url=output.trim();
  if(!/^http:\/\/127\.0\.0\.1:\d{1,5}$/.test(url)||Number(new URL(url).port)>65535)throw Error('工作台未返回有效的本机地址。');
  if(process.argv.includes('--check'))console.log(url);
  else spawn('cmd.exe',['/c','start','',url],{windowsHide:true,stdio:'ignore'}).on('error',error=>{console.error(error.message);process.exitCode=1;});
}catch(error){
  console.error('工作台启动失败：'+(error.message||error));process.exitCode=1;
}
