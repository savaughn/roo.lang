#!/usr/bin/env python3
"""Build an isolated screenshot-free media-event probe from the local ssrun driver."""
from pathlib import Path
import argparse
import os
import shlex
import subprocess

p = argparse.ArgumentParser(description=__doc__)
p.add_argument('--emulator', type=Path, default=Path(os.environ.get('SAROO_EMU', 'saroo-macos/emu/mednafen')))
p.add_argument('--out', type=Path, default=Path('build/sakura-wars-2/swap-research'))
a = p.parse_args()
root, out = a.emulator.resolve(), a.out.resolve()
out.mkdir(parents=True, exist_ok=True)
s = (root/'driver/ssrun.cpp').read_text()
s = s.replace('"../mednafen-1.32.1/src/ss/', '"'+str(root/'mednafen-1.32.1/src/ss/')+'/')
needle = '  EmulateSpecStruct es;'
assert s.count(needle) == 1
s = s.replace(needle, r'''
  // Synthetic frontend events, independent of story progress. No screenshots.
  static const double sample_times[] = {19,39,44,50,65,85,110};
  static unsigned sample_idx = 0;
  static FILE* swaplog = fopen((out + "/media-events.txt").c_str(), "w");
  if(sample_idx < 7 && t >= sample_times[sample_idx])
  {
   fprintf(swaplog, "sample %.3f pc=%08x pr=%08x inf=",t,
     MDFN_IEN_SS::CPU[0].PC, MDFN_IEN_SS::CPU[0].PR);
   for(uint32 addr=0x06003bc0;addr<0x06003bc8;addr++)
    fprintf(swaplog,"%02x",gi->CheatInfo.MemRead(addr));
   fprintf(swaplog," sentinel=");
   for(uint32 addr=0x0287f000;addr<0x0287f010;addr++)
    fprintf(swaplog,"%02x",gi->CheatInfo.MemRead(addr));
   fprintf(swaplog," entry=");
   for(uint32 addr=0x06005000;addr<0x06005010;addr++)
    fprintf(swaplog,"%02x",gi->CheatInfo.MemRead(addr));
   fprintf(swaplog,"\n");fflush(swaplog);
   sample_idx++;
  }
  if(const char* schedule = getenv("SW2_MEDIA_EVENTS"))
  {
   static std::vector<bool> done;
   std::string events(schedule);size_t pos=0;unsigned index=0;
   while(pos < events.size())
   {
    double when;unsigned state,disc;
    const size_t end=events.find(',',pos);
    const std::string ev=events.substr(pos,end==std::string::npos?end:end-pos);
    if(sscanf(ev.c_str(),"%lf:%u:%u",&when,&state,&disc)!=3) abort();
    if(done.size()<=index) done.push_back(false);
    if(!done[index] && t>=when)
    {
     MDFNI_SetMedia(0,state,disc,0);
     fprintf(swaplog,"event %.3f state=%u disc=%u\n",t,state,disc);
     fflush(swaplog);done[index]=true;
    }
    index++;
    if(end==std::string::npos) break;
    pos=end+1;
   }
  }
''' + needle)
source = out/'ssrun_swap.cpp'
source.write_text(s)
cwd = root/'build/src'
def make(target):
    return shlex.split(subprocess.check_output(['make','-s','-f',str(root/'driver/vars.mk'),target],cwd=cwd,text=True))
obj = out/'ssrun_swap.o'
compile_cmd = make('print-cxx')+['-c',str(source),'-o',str(obj)]
subprocess.run(compile_cmd,cwd=cwd,check=True)
libs = [x for x in make('print-ldadd') if x not in ('drivers/libmdfnsdl.a','sexyal/libsexyal.a','-lSDL2')]
link_cmd = make('print-ld')+['-o',str(out/'ssrun-swap'),str(obj)]+make('print-objs')+libs+[str(root/'build/saroo/libsaroo_fw.a')]
subprocess.run(link_cmd,cwd=cwd,check=True)
(out/'build-commands.txt').write_text(shlex.join(compile_cmd)+'\n'+shlex.join(link_cmd)+'\n')
print(out/'ssrun-swap')
