import sys, types, wave, numpy as np, json
sys.modules['av']=types.ModuleType('av')
from faster_whisper import WhisperModel
M='build/speech-models/models--Systran--faster-whisper-large-v3/snapshots/edaa852ec7e145841d8ffdb056a99866b5f0a478'
w=wave.open('build/black-matrix/graphics/fmv/audio/PROLOGUE.wav'); a=np.frombuffer(w.readframes(w.getnframes()),np.int16).astype(np.float32)/32768
m=WhisperModel(M,device='cpu',compute_type='int8')
out={}
for lo,hi in [(67.5,77.5),(117,128),(120.8,127.5),(139,148)]:
    for beam,temp in [(5,0.0),(1,0.0)]:
        seg,_=m.transcribe(a[int(lo*16000):int(hi*16000)],language='ja',beam_size=beam,temperature=temp,vad_filter=False,condition_on_previous_text=False,word_timestamps=True)
        seg=list(seg)
        txt=''.join(s.text for s in seg)
        words=[(round(lo+x.start,2),x.word,round(x.probability,2)) for s in seg for x in (s.words or [])]
        print(f'[{lo}-{hi}] beam{beam}: {txt}'); print('   ',words); sys.stdout.flush()
