"""In-container Bash relay and API tool schema. Contains no credentials."""

worker=r'''
import json,sys,subprocess,os,signal,tempfile
for line in sys.stdin:
    action=json.loads(line)
    if action is None: break
    with tempfile.TemporaryFile() as f:
        p=subprocess.Popen(['/bin/bash','-c',action['command']],stdin=subprocess.DEVNULL,
                           stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
        try: status=p.wait(timeout=action['seconds'])
        except subprocess.TimeoutExpired:
            try: os.killpg(p.pid,signal.SIGKILL)
            except ProcessLookupError: pass
            p.wait(); status=124
        size=f.tell();f.seek(0)
        if size>12000:
            data=f.read(6000)+b'\n...output clipped...\n'
            f.seek(-6000,2);data+=f.read()
        else:data=f.read()
    print(json.dumps({'exit':status,'output':data.decode('utf8','replace')}),flush=True)
'''
tool=dict(type='function',name='shell',description='Run Bash in the task container. The filesystem persists, working directory starts at /tmp each time. Read inputs from /task, write the required final board to /output. Only the first and last 6000 bytes of long outputs are shown. Finish with a final message when done.',strict=True,parameters=dict(type='object',properties={'command':{'type':'string'},'seconds':{'type':'integer','description':'Command timeout in seconds, 1 to remaining task budget.'}},required=['command','seconds'],additionalProperties=False))
