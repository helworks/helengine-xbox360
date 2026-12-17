# Adapted from helengine-ps3/tools/harness/capture for the Xenia menu bar and guest surface.
"""Xenia one-launch capture, plus an offline packet and pixel verifier."""
import hashlib
import json
from pathlib import Path
import re
import subprocess as sp
import time

if __package__:
    from . import surface
else:
    import surface
from time import monotonic_ns
check = surface.check
FILES = ('master.mkv','capture.log','capture-progress.txt')


def digest(path):
    """/// Stream the entire master rather than buffering it in memory."""
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1<<20),b''):
            h.update(block)
    return h.hexdigest()


def sync():
    """/// Bound clock projection error by bracketing a real-time sample."""
    a = monotonic_ns()
    wall = time.time_ns()
    b = monotonic_ns()
    check(b-a<1000000,'clock uncertainty')
    return [(a+b)//2,wall,b-a]


def command(folder,display):
    """/// Preserve each x11grab PTS including startup and shutdown."""
    return ['ffmpeg','-hide_banner','-nostats','-loglevel','info','-n','-f','x11grab',
            '-draw_mouse','0','-framerate','60','-video_size','1280x745','-thread_queue_size','32',
            '-use_wallclock_as_timestamps','1','-i',display,'-copyts','-vf',
            'settb=1/1000000,showinfo=checksum=0','-fps_mode','passthrough',
            '-enc_time_base','1:1000','-c:v','libx264rgb','-qp','0','-preset','ultrafast',
            '-threads','2','-flush_packets','1','-cluster_time_limit','1000',
            '-progress',str(folder/FILES[2]),'-stats_period','0.5',str(folder/FILES[0])]


def stamps(text):
    """/// Use integer microseconds, avoiding rounded pts_time diagnostics."""
    rows = re.findall(r'Parsed_showinfo_\d+ @ [^\]]+\]\s+n:\s*(\d+)\s+pts:\s*(-?\d+)',text)
    check(rows and 'config in time_base: 1/1000000' in text,'missing capture timestamps')
    check(all(int(n)==i for i,(n,t) in enumerate(rows)),'missing grabs')
    return [int(t)*1000 for n,t in rows]


class Recorder:
    """/// Own one FFmpeg process and its private display witness for one Xenia launch."""

    def __init__(self, out):
        """/// Use the existing private run folder and never replace prior capture files."""
        self.out = Path(out)
        self.owner = None
        self.process = None

    def __enter__(self):
        """/// Verify isolation before any frame, and wait for an actual grab before bootstrap."""
        check(not any((self.out/n).exists() for n in (*FILES,'capture.json')),'existing recording')
        self.display,self.server = surface.private()
        check(not surface.windows(self.display),'display not empty')
        self.start = sync()
        log = self.out/FILES[1]
        with log.open('xb') as stream:
            self.process = sp.Popen(command(self.out,self.display),stdin=sp.PIPE,stdout=sp.DEVNULL,stderr=stream)
        try:
            deadline = monotonic_ns()+10**10
            while not re.search(rb'\]\s+n:\s*0\s+pts:',log.read_bytes()):
                check(monotonic_ns()<deadline and self.process.poll() is None,'capture startup')
                time.sleep(.01)
            return self
        except BaseException:
            self.finish()
            raise

    def bind(self,pid):
        """/// Tie the first launched game surface to its reported emulator PID."""
        check(self.owner is None,'second launch')
        self.owner = surface.bind(self.display,pid)
        self.bound = self.mark()
        return self.bound

    def mark(self):
        """/// Timestamp a journal boundary without requesting a new presentation."""
        check(self.process.poll() is None,'recorder exited')
        return monotonic_ns()

    def finish(self):
        """/// Request a muxer flush via stdin and reap even a stalled encoder."""
        try:
            self.process.communicate(input=b'q',timeout=20)
        except sp.TimeoutExpired:
            self.process.kill()
            self.process.wait()
            raise

    def __exit__(self,kind,exc,tb):
        """/// Publish a receipt only for a complete process lifetime and admitted owner."""
        self.finish()
        if kind is not None:
            return
        end = sync()
        check(self.process.returncode==0 and self.owner,'unbound or failed recording')
        doc = dict(display=self.display,server=self.server,start=self.start,end=end,bound=self.bound,
                   owner=self.owner,rc=self.process.returncode,files={n:digest(self.out/n) for n in FILES})
        with (self.out/'capture.json').open('x') as f:
            json.dump(doc,f,sort_keys=True)


def hash_rgb(stream, size):
    """One digest per packet. Reuse only after comparing every byte of the RGB frame."""
    rgb = []
    previous = None
    while frame := stream.read(size):
        check(len(frame) == size, 'partial RGB frame')
        rgb.append(rgb[-1] if previous == frame else hashlib.sha256(frame).hexdigest())
        previous = frame
    return rgb


def media(path):
    """/// Independently count video packets and hash every decoded RGB24 image in display order."""
    data = json.loads(sp.check_output(['ffprobe','-v','error','-show_streams','-show_packets',
                                     '-show_entries','packet=pts:stream=index,codec_name,width,height,pix_fmt,time_base',
                                     '-of','json',str(path)]))
    s, = data['streams']
    check([s[k] for k in ('codec_name','width','height','pix_fmt','time_base')]==
          ['h264',1280,745,'gbrp','1/1000'],'unexpected master stream')
    pts = [int(p['pts'])*1000000 for p in data['packets']]
    # Keep the Matroska clock when feeding the byte comparison. A nominal
    # 1/60 output clock can round two distinct grabs onto the same rawvideo DTS.
    command = ['ffmpeg','-v','error','-xerror','-nostdin','-threads','2',
               '-i',str(path),'-pix_fmt','rgb24','-fps_mode','passthrough',
               '-enc_time_base','1:1000','-f','rawvideo','-']
    with sp.Popen(command, stdout=sp.PIPE) as decoder:
        rgb = hash_rgb(decoder.stdout, 1280*745*3)
        check(decoder.wait() == 0, 'RGB decoder failed')
    check(len(rgb)==len(pts) and all(re.fullmatch('[0-9a-f]{64}',v) for v in rgb),'decoder count')
    return pts,rgb


def inspect_master(out):
    """/// Return relative nanoseconds for rule B. The caller must audit journal steady boundaries."""
    out = Path(out)
    doc = json.loads((out/'capture.json').read_bytes())
    check(doc['rc']==0 and doc['files']=={n:digest(out/n) for n in FILES},'capture receipt')
    owner = doc['owner']
    check(owner['geometry']==[0,0,1280,745,0,24] and owner['window']>0 and owner['pid']>0,
          'wrong surface')
    a,b = doc['start'],doc['end']
    check(all(0<=s[2]<1000000 for s in (a,b)) and abs((a[1]-a[0])-(b[1]-b[0]))<2000000,
          'clock drift')
    g = stamps((out/FILES[1]).read_text(errors='replace'))
    wall = g[0]
    origin = wall-a[1]+a[0]
    check(a[1]<=wall<=g[-1]<=b[1] and origin<=doc['bound']<=origin+g[-1]-wall,'binding outside capture')
    progress = (out/FILES[2]).read_text()
    counters = dict(line.split('=',1) for line in progress.splitlines() if '=' in line)
    check([counters.get(k) for k in ('progress','frame','dup_frames','drop_frames')]==
          ['end',str(len(g)),'0','0'],'encoder counters')
    master = out/FILES[0]
    p,rgb = media(master)
    check(len(g)==len(p) and all(abs(x-y)<=1000000 for x,y in zip(g,p)),'packet correspondence')
    check(all(x<y for x,y in zip(g,g[1:])) and sorted(p)==p,'nonmonotonic capture')
    d = [t-wall-i*16667000 for i,t in enumerate(g)]
    return dict(master=master,pid=owner['pid'],owner=owner,bound=doc['bound'],origin=origin,
                wall=wall,progress=progress,grabs=[t-wall for t in g],packets=[t-wall for t in p],
                rgb=rgb,cadence=dict(count=len(g),maxLatenessNs=max(d)-min(d)))
