# One-off script kept as a record of how PSEL_s6.bin and the name tables were made.
# It imports helper modules (load, dec8, pp) that lived in a session scratch folder
# and are not in this repository; set WACH_SCRATCH to a folder holding them.
import os,sys,struct,hashlib
for _d in os.environ.get('WACH_SCRATCH','').split(os.pathsep):
    if _d: sys.path.insert(0,_d)
from load import sec
from dec8 import dec, T
from pp import P
JP2C={v:k for k,v in T.items() if v!=' '}
EN2C={c:i for i,c in ((chr(65+i),11+i) for i in range(26)) } if False else None
def en_codes(s):
    out=[]
    for ch in s:
        if ch==' ': out.append(0)
        elif ch.isdigit(): out.append(1+int(ch))
        elif 'A'<=ch<='Z': out.append(11+ord(ch)-65)
        elif ch=='・': out.append(0x2f)
        elif ch=='ー': out.append(0x30)
        elif ch=='?': out.append(0x31)
        elif ch=='!': out.append(0x32)
        else: raise ValueError(ch)
    return out
# Japanese (decoded) -> English candidates, longest first (each is an abbreviation of the same text)
M={}
def a(jp,*en): M[jp]=list(en)
# playable names
a('ルシアン・ティラー','LUCIAN TILLER','LUCIAN T'); a('キャロル・ミュー','CARROL MEW','CARROL M')
a('タイタス・グローン','TITUS GROAN','TITUS G'); a('フランキー・ザッパ','FRANKIE ZAPPA','FRANKIE Z')
a('スモール・フェイシズ','SMALL FACES','SMALLFACES'); a('オレンジ・デラックス','ORANGE DELUXE','ORANGE DLX')
a('ケミカル','CHEMICAL','CHEM'); a('ヴェルベット','VELVET'); a('アイドル・レース','IDLE RACE','IDLERACE')
a('ファットボーイ・スリム','FATBOY SLIM'); a('デュレン・マット','DURRENMATT','DURRENMT'); a('ブノワ','BENOIT','BEN')
a('ゲオルグ・カーン','GEORGE KAHN','GEORGE K'); a('レオノーラ','LEONORA','LEONO')
# playable weapons / attacks
a('ソードオブシュルト','SCHULT SWORD','SCHULT SW'); a('ヴューテンストーム','RAGE STORM','RAGESTORM')
a('デュナミートエクストリーム','DYNAMIT EXTRM')
a('ヴァイヒフィスト','SOFT FIST','SOFTFIST'); a('カインバックフィッシュ','KAIN BACKFS'); a('シュトゥルムブリューテ','STURM BLUTE')
a('ドンナーンランス','DONNER LANCE','DONLANCE'); a('クレフティヒスロー','KRAFTIG THROW','KRAFTIGTHROW','KRAFTHROW')
a('フールオンザファルバイル','FOOL FALLBEIL','FOOLFALLBEIL')
a('タプファーヘルム','TAPFER HELM','TAPFERHM'); a('クラウチングカノーネ','CROUCHING GUN','CROUCH GUN'); a('クラフトアクトアッパー','KRAFT UPPER')
a('ブーメランフリューゲル','BOOMER WING'); a('シュヴァルベカッター','SWALLOW CUT','SWALLOWCUT'); a('ツインターンファルケ','TWIN FALKE')
a('パンツァーファウストDX','PZRFAUST DX'); a('グレネードヴェルファー','GRENADE LCH'); a('ツヴァイマールグレネード','2X GRENADE')
a('エンデルングボール','CHANGE BALL','CHGE BALL'); a('リーゼングロースバーレル','GIANT BARREL'); a('ドレーウングシュート','SPIN SHOOT')
a('ディヒテリッシュボウ','POETIC BOW'); a('ルーイヒサザンウインド','CALM S WIND'); a('ハイリヒノーザンストーム','HOLY N STORM')
a('フェアエンダーングローブ','CHANGE GLOBE'); a('ニートリヒスキップ<89>ラブ','SKIP・LOVE'); a('リューリヒアタック<89>ピース','ATTACK・PEACE')
a('シュピッツェナイフ','TIP KNIFE'); a('ミリオンメテオーレ','1M METEOR'); a('シューティングシュテルン','SHOOTING STAR','SHOOTINGSTAR')
a('スレッジソード','SLEDGE SWORD','SLEDGE'); a('ブロウダウンリンゲ','BLOWDOWN'); a('ドライガングゲトリーベ','3GEAR DRIVE')
a('アルターブラオドラゴン','BLUE DRAGON'); a('リュウーガーショウーザン','RYUGA SHOZAN'); a('オウギーリュウーザンーラク','OGI RYUZAN')
a('グルントザッツブレード','GRUND BLADE'); a('シュトルツシュトーツ','STOLZ STOSS','STOLZSTOSS'); a('ファレングライヒフェレン','FAREN GLEICH')
a('モーントラング<89>クルツ','LONG・SHORT'); a('コダチノホウーツバメ','TSUBAME'); a('タチノチュウダンーイズナ','CHUDAN IZUNA')
# MM short names (right aligned, 11 wide)
for j,e in [('ルシアン','LUCIAN'),('キャロル','CARROL'),('タイタス','TITUS'),('ザッパ','ZAPPA'),('スモール','SMALL'),('オレンジ','ORANGE'),
 ('アイドル','IDLE'),('ファットボーイ','FATBOY'),('デュレン','DURRENMATT'),('ゲオルグ','GEORGE'),('レオーメ','LEOME'),('オイスター','OYSTER'),
 ('ヴラド','VLAD'),('ヘルダー','HOLDER'),('ワルター','WALTER'),('ジルベルト','GILBERTO'),('スラップ','SLAPP'),('カリフ','CALIPH'),
 ('チェザール','CAESAR'),('アニタ','ANITA'),('スタイル','STYLE'),('ノイエ・ヴラド','NEUE VLAD'),('ミザル','MIZARU'),('イワザル','IWAZARU'),
 ('キカザル','KIKAZARU'),('ディスチャージ','DISCHARGE'),('ピックバッグ','PICKBAG'),('テンペスト','TEMPEST'),('メトロ','METRO'),
 ('ベリル・A','BERYL A'),('ベリル・B','BERYL B'),('PFM','PFM'),('バンディッツ・A','BANDITS A'),('バンディッツ・B','BANDITS B'),
 ('ブラインド・ロード','BLIND LORD'),('コンフリクト','CONFLICT'),('G・イージー','G EASY')]: a(j,e)
for L in 'ABCD':
    a('ブラインド・Gー'+L,'BLIND GUARD '+L,'BLIND G '+L)
    a('ブラインド・ガーディアンー'+L,'BLIND GUARD '+L)
for j,e in [('ベリルーA','BERYL A'),('ベリルーB','BERYL B'),('バンディッツーA','BANDITS A'),('バンディッツーB','BANDITS B')]: a(j,e)
# MM full names
for j,e in [('マダム・レオノーラ','MADAME LEONORA'),('ミス・レオーメ','MISS LEOME'),('ブルー・オイスター','BLUE OYSTER'),('ヴラド・レインズ','VLAD REINS'),
 ('ヘルダー・リーン','HOLDER LEAN'),('ワルター・ワンダレイ','WALTER WANDLEY'),('ジルベルト・ジル','GILBERTO GIL'),('スラップ・ハッピー','SLAPP HAPPY'),
 ('カリフ・ヴァセック','CALIPH VASEK'),('アニタ・デコブラ','ANITA DECOBRA'),('スタイル・カウンシル','STYLE COUNCIL'),('ノイエ・ヴラド','NEUE VLAD'),
 ('ガーディアン・イージー','GUARDIAN EASY')]: a(j,e)
# MM enemy weapons / attacks
for j,e in [('トイフリッシュアーム',['DEVILISH ARM']),('ライトアームゼーゲン',['R ARM SEGEN']),('スチームシュトラール',['STEAM BEAM']),
 ('ドライファハストローク',['TRIPLE STROKE']),('トルハイト',['TORHEIT']),('グラオザームシザース',['CRUEL SHEARS']),
 ('ブェルーアウィップ',['BUERUA WHIP']),('シュランゲファング',['SNAKE FANG']),('テートリヒサイス',['DEATH SCYTHE']),
 ('トーデスシュトラーフェ',['DEATH PENALTY']),('クリークスパイラル',['WAR SPIRAL']),('ヘリッシュエッジ',['HELLISH EDGE']),
 ('フリーゲンスクロウ',['FLYING CLAW']),('アインシュラークサンダー',['THUNDERSTRIKE']),('リープリングライフル',['SWEET RIFLE']),
 ('エクサクトシューティング',['EXACT SHOOT']),('ローツェンハンマー',['ROTZ HAMMER']),('スイングシュレーガー',['SWING SLUGGER']),
 ('エントヴィックルング',['DEVELOPMENT']),('エントエアゲープニス',['ENDERGEBNIS']),('スレッジハンマー',['SLEDGEHAMMER']),
 ('スレッジシューター',['SLEDGE SHOOT']),('スレッジボウ',['SLEDGE BOW']),('ミザルチャクラム',['CHAKRAM']),('イワザルエッジ',['IWAZARU EDGE']),
 ('キカザルナイフ',['KIKA KNIFE']),('スレッジカノン',['SLEDGECANNON']),('スレッジバスソー',['SLEDGE SAW']),('スレッジスピア',['SLEDGE SPEAR']),
 ('スレッジスティック',['SLEDGE STICK']),('スレッジクラッカー',['SLEDGE CRKR']),('スレッジショット',['SLEDGE SHOT']),('ガトリング',['GATLING']),
 ('スレッジゴーガン',['SLEDGE GOGUN']),('スレッジブレード',['SLEDGE BLADE']),('アーム',['ARM']),('スレッジカタール',['SLEDGE KATAR'])]: a(j,*e)

def fit(jp,cap,log=None):
    for e in M[jp]:
        if len(e)<=cap: return e
    raise ValueError('no fit %s %d %s'%(jp,cap,M[jp]))

def apply_psel(d,base):
    d=bytearray(d); rows=[]
    for u,p in enumerate(P):
        pos=p+base
        for s in range(4):
            ln,_,_=struct.unpack_from('>3H',d,pos)
            jp=dec(struct.unpack_from('>%dH'%ln,d,pos+6)); e=fit(jp,ln)
            cs=en_codes(e)+[0]*(ln-len(e))
            for i,c in enumerate(cs): struct.pack_into('>H',d,pos+6+2*i,c)
            rows.append((pos+6,ln,jp,e)); pos+=6+2*ln
    return bytes(d),rows

SHORT=11; NSHORT=46; REC0=0x1fa; STRIDE=55; NREC=46
FIELDS=[('name',0,16,14),('weapon',16,13,12),('attack1',29,13,13),('attack2',42,13,13)]
def mm_fields(d):
    """yield (offset,width,align,cap,kind,rec) for each non-blank non-filler field"""
    for i in range(NSHORT):
        yield (i*SHORT,SHORT,'R',SHORT,'short',i)
    for r in range(NREC):
        for nm,off,w,cap in FIELDS:
            yield (REC0+r*STRIDE+off,w,'L',cap,nm,r)
def apply_mm(d):
    d=bytearray(d); rows=[]
    for off,w,al,cap,kind,r in mm_fields(d):
        f=bytes(d[off:off+w]); s=f.strip(b'\0')
        if not s or set(s)=={0x30}: continue
        jp=dec(s); e=fit(jp,cap)
        cs=en_codes(e); cs=cs+[0]*(w-len(cs)) if al=='L' else [0]*(w-len(cs))+cs
        d[off:off+w]=bytes(cs); rows.append((off,w,jp,e,kind,r,len(s)))
    return bytes(d),rows

if __name__=='__main__':
    OUT=os.path.dirname(os.path.abspath(__file__))+'/'
    md=[]
    k,d=sec('PSEL.PAC',6); n,rows=apply_psel(d,0); assert len(n)==len(d)
    open(OUT+'PSEL_s6.bin','wb').write(n); psel=rows
    k,d=sec('STDAT.PAC',1); n2,rows2=apply_psel(d,-0x4e8); assert len(n2)==len(d)
    open(OUT+'STDAT_s1.bin','wb').write(n2)
    k,d=sec('MM01.PS',8); n3,rows3=apply_mm(d); assert len(n3)==len(d)
    open(OUT+'MM01_s8.bin','wb').write(n3)
    import json; json.dump({'psel':psel,'stdat':rows2,'mm':rows3},open(W+'/rows.json','w'),ensure_ascii=False)
    print(len(psel),len(rows2),len(rows3))
