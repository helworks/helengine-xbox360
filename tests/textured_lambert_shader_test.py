"""Execute actual assembled ALU/fetch words against independent Lambert references."""
import argparse,importlib.util,math,pathlib,re,sys,unittest
p=argparse.ArgumentParser();p.add_argument('--repo',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]);args,remaining=p.parse_known_args();sys.argv=[sys.argv[0]]+remaining
spec=importlib.util.spec_from_file_location('xenos_asm',args.repo/'tools/xenos_asm.py');xa=importlib.util.module_from_spec(spec);spec.loader.exec_module(xa)
def execute(source,vertex,constants):
 words,listing=xa.assemble(source);r=[[0.]*4 for _ in range(64)];out={}
 for line in listing:
  match=re.match(r'\s*/\*\s*(\d+)\s*\*/',line)
  if not match:continue
  slot=int(match[1]);d0,d1,d2=words[slot*3:slot*3+3]
  if 'vfetch_' in line:
   dest=(d0>>12)&63;offset=(d2>>8)&0x7fffff;fmt=(d1>>16)&63;n={36:1,37:2,38:4,57:3}[fmt];values=vertex[offset:offset+n];swz=d1&4095
   r[dest]=[(values[c] if c<n else 0.) if c<4 else 0. if c==4 else 1. if c==5 else r[dest][i] for i,c in enumerate((swz>>(i*3))&7 for i in range(4))];continue
  if 'tfetch' in line:raise AssertionError('Vertex program unexpectedly samples texture')
  src=[]
  for j in range(3):
   reg=(d2>>(16-j*8))&255;temp=(d2>>(31-j))&1;v=r[reg] if temp else constants[reg];swz=(d1>>(16-j*8))&255;neg=-1 if(d1>>(26-j))&1 else 1
   src.append([neg*v[(i+((swz>>(i*2))&3))&3] for i in range(4)])
  op=(d2>>24)&31
  if op==0:v=[a+b for a,b in zip(src[0],src[1])]
  elif op==1:v=[a*b for a,b in zip(src[0],src[1])]
  elif op==2:v=[max(a,b) for a,b in zip(src[0],src[1])]
  elif op==3:v=[min(a,b) for a,b in zip(src[0],src[1])]
  elif op==11:v=[a*b+c for a,b,c in zip(*src)]
  elif op in(15,16):v=[sum(src[0][i]*src[1][i] for i in range(4 if op==15 else 3))]*4
  else:raise AssertionError('Unexpected vector opcode '+str(op))
  mask=(d0>>16)&15;dest=d0&63;target=out.setdefault(dest,[0.]*4) if(d0>>15)&1 else r[dest]
  for i in range(4):
   if mask>>i&1:target[i]=v[i]
  scalar=(d0>>26)&63;smask=(d0>>20)&15
  if smask:
   if scalar!=21:raise AssertionError('Unexpected scalar opcode '+str(scalar))
   value=src[2][3];inv=1/math.sqrt(value) if value>0 else 0.;sdest=(d0>>8)&63
   for i in range(4):
    if smask>>i&1:r[sdest][i]=inv
 return out
class TexturedLighting(unittest.TestCase):
 def shader(self):
  new=args.repo/'shaders/textured_lit.vs.xasm'
  return(new if new.exists() else args.repo/'shaders/textured.vs.xasm').read_text()
 def shade(self,normal=(1.,0.,0.),scale=(1.,1.,1.),light=(1.,0.,0.),ambient=(0.,0.,0.),light_color=(1.,1.,1.)):
  vertex=[.1,.2,.3,*normal,.23,.71,1.,1.,1.,1.];c=[[0.]*4 for _ in range(256)]
  for i in range(4):c[i][i]=1.
  # Analytic inverse-transpose of diagonal scale. Global magnitude is irrelevant after GPU normalization.
  for i in range(3):c[4+i][i]=1./scale[i]
  c[8]=[.8,.6,.4,1.];c[9]=[*light,0.];c[10]=[*ambient,1.];c[11]=[*light_color,0.]
  return execute(self.shader(),vertex,c)
 def test_directional_on_off_and_ambient_albedo(self):
  self.assertEqual(self.shade(light_color=(0.,0.,0.))[0],[0.,0.,0.,1.])
  self.assertEqual(self.shade()[0],[.8,.6,.4,1.])
  for actual,expected in zip(self.shade(light_color=(0.,0.,0.),ambient=(.25,.5,.75))[0],[.2,.3,.3,1.]):self.assertAlmostEqual(actual,expected,places=7)
 def test_oblique_nonuniform_normal_is_renormalized(self):
  n=1/math.sqrt(2);color=self.shade((n,n,0.),(4.,1.,.1),(0.,1.,0.))[0];expected=1/math.sqrt(1.0625)
  for actual,base in zip(color[:3],(.8,.6,.4)):self.assertAlmostEqual(actual,base*expected,places=6)
 def test_mirror_changes_normal_direction(self):
  self.assertEqual(self.shade(scale=(-2.,1.,1.))[0],[0.,0.,0.,1.])
  self.assertEqual(self.shade(scale=(-2.,1.,1.),light=(-1.,0.,0.))[0],[.8,.6,.4,1.])
 def test_uv_and_position_preserved(self):
  out=self.shade();self.assertEqual(out[1][:2],[.23,.71]);self.assertEqual(out[62],[.1,.2,.3,1.])
if __name__=='__main__':unittest.main()
