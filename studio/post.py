import numpy as np,os,math
from PIL import Image,ImageFilter,ImageDraw
HERE=os.path.dirname(os.path.abspath(__file__));os.chdir(HERE);A=HERE+'/../Resources/art/';os.makedirs(A,exist_ok=True)
B=(.530,.606,.262,.292) # x0,x1,y0,y1 (y từ dưới) quanh chữ VOLUME
FW,AR,CAM=18.6,3200/2080,34
def patch(im,f):
    if os.path.exists(f):
        p=Image.open(f).convert(im.mode);im.paste(p,(round(B[0]*im.width),im.height-round(B[3]*im.height)))
    return im
def toPx(im,x,y,z):
    k=CAM/(CAM-z)/FW;return (x*k+.5)*im.width,(.5-y*k*AR)*im.height,k*im.width
def fan(im):   # vệt sáng hình quạt trên rãnh đĩa
    cx,cy,k=toPx(im,-4.43,.05,1.205);a=np.asarray(im).astype(np.float32);h,w=a.shape[:2];y,x=np.mgrid[:h,:w];dx,dy=x-cx,y-cy;r=np.hypot(dx,dy)/k;t=np.arctan2(dy,dx)
    rng=np.random.default_rng(3);tr=np.interp(r,np.linspace(0,3,2400),.72+.28*rng.random(2400))
    g=0
    for c,wd,s in((-2.25,.20,1),(-2.25+math.pi,.17,.72),(-.95,.10,.28),(-.95+math.pi,.1,.22)):
        d=np.angle(np.exp(1j*(t-c)));g=g+s*np.exp(-(d/wd)**2/2)
    m=np.clip((r-1.16)/.03,0,1)*np.clip((2.66-r)/.03,0,1)
    for q in(1.42,1.77,2.03,2.36): m*=1-.75*np.exp(-((r-q)/.011)**2)
    L=(g*m*tr*.27)[...,None]*np.array([255,244,228],np.float32)
    a[...,:3]=255-(255-a[...,:3])*(255-L)/255
    return Image.fromarray(a.clip(0,255).astype('uint8'),im.mode)
def clean(im):   # bóng đổ: bỏ vân nền lọt vào, làm mượt, giữ nguyên vật thể
    a=np.asarray(im).astype(np.float32);al=a[...,3]/255;m=Image.fromarray(((al>.965)*255).astype('uint8')).filter(ImageFilter.MaxFilter(3));m=np.asarray(m)/255.
    B_=lambda z:np.asarray(Image.fromarray((z*255).astype('uint8')).filter(ImageFilter.GaussianBlur(9))).astype(np.float32)/255
    sh=B_(al*(1-m))/np.maximum(B_(1-m),1e-3);sh=np.clip((sh-.07)/.93,0,1)*.9
    keep=m[...,None];a[...,:3]=a[...,:3]*keep+np.array([14,8,5])*(1-keep);a[...,3]=255*(al*m+sh*(1-m));return Image.fromarray(a.clip(0,255).astype('uint8'),'RGBA')
for s in('wood','tile','clear'):
    f=f'out/{s}_bg.jpg' if s!='clear' else 'out/clear_nobg.png'
    if os.path.exists(f):
        im=patch(Image.open(f).convert('RGB'),f'out/{s}_bg_patch.jpg');src=im.copy()
        if s!='tile':im=fan(im)
        if s!='clear':im.save(A+f'{s}_bg.jpg',quality=91,subsampling=0)
        # bóng đổ + trục giữa nằm trên nhãn đĩa
        cx,cy,k=toPx(src,-4.43,.05,1.212);R=.99*1.02*k;c=src.transform((560,560),Image.AFFINE,(2*R/560,0,cx-R,0,2*R/560,cy-R),Image.BICUBIC)
        g=np.asarray(c).astype(np.float32);l=g.max(2);ref=np.percentile(l,92);al=np.clip(1-l/ref,0,1);yy,xx=np.mgrid[:560,:560];rr=np.hypot(xx-280,yy-280)/280*1.02*.99
        al[rr>.985]=0;o=np.zeros((560,560,4),np.float32);o[...,3]=al*255
        sp=np.clip((.089-rr)/.006,0,1)[...,None];o[...,:3]=g*sp;o[...,3:]=o[...,3:]*(1-sp)+255*sp
        Image.fromarray(o.astype('uint8'),'RGBA').save(A+f'{s}_shade.png')
        if s!='tile':
            x,y,k=toPx(src,6,.95,.11 if s=='wood' else .09);h=2.188*k;W=900;ca,sa=math.cos(.05),math.sin(.05);q=2*h/W
            c=src.transform((W,W),Image.AFFINE,(ca*q,-sa*q,x+(-ca+sa)*h,sa*q,ca*q,y+(-sa-ca)*h),Image.BICUBIC);g=np.asarray(c).astype(np.float32);g=g/np.percentile(g,90,axis=(0,1)).max()*250
            Image.fromarray(g.clip(0,255).astype('uint8')).save(A+f'{s}_sleeve.png')
    f=f'out/{s}_nobg.png'
    if os.path.exists(f):
        im=patch(Image.open(f).convert('RGBA'),f'out/{s}_nobg_patch.png');im=im if s=='clear' else clean(im);(fan(im) if s!='tile' else im).save(A+f'{s}_nobg.webp',quality=92)
for s in('wood','tile','clear'):
    if os.path.exists(f'out/{s}_arm.png'):Image.open(f'out/{s}_arm.png').save(A+f'{s}_arm.webp',quality=93)
