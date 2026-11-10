from PIL import Image, ImageDraw, ImageFont, ImageFilter
XB=B="fonts/Poppins-ExtraBold.ttf"
C1,C2,GOLD=(12,74,110),(16,185,129),(250,204,21)
def grad(w,h):
    im=Image.new("RGB",(w,h)); px=im.load()
    for y in range(h):
        for x in range(0,w,2):
            k=(x/w)*0.6+(y/h)*0.4; c=tuple(int(C1[i]*(1-k)+C2[i]*k) for i in range(3)); px[x,y]=c
            if x+1<w: px[x+1,y]=c
    return im
def coin(d,cx,cy,r):
    d.ellipse((cx-r,cy-r,cx+r,cy+r),fill=GOLD); d.ellipse((cx-r*0.8,cy-r*0.8,cx+r*0.8,cy+r*0.8),outline=(202,138,4),width=max(3,r//14))
    f=ImageFont.truetype(XB,int(r*1.05)); d.text((cx,cy+r*0.04),"Rs",font=f,fill=(120,53,15),anchor="mm")
# logo
L=1080; im=grad(L,L); d=ImageDraw.Draw(im)
coin(d,L//2,int(L*0.36),int(L*0.2))
d.text((L//2,int(L*0.68)),"PAISA",font=ImageFont.truetype(XB,170),fill="white",anchor="mm")
d.text((L//2,int(L*0.83)),"SMART",font=ImageFont.truetype(XB,170),fill=GOLD,anchor="mm")
im.save("logo.png")
im.convert("RGB").resize((640,640)).save("logo.jpg",quality=92)
def cover(w,h,name,safe_h=None,tag=True):
    im=grad(w,h); d=ImageDraw.Draw(im)
    deco=Image.new("RGBA",(w,h),(0,0,0,0)); dd=ImageDraw.Draw(deco)
    for i,(fx,fy,fr) in enumerate([(0.08,0.2,0.18),(0.92,0.85,0.22),(0.8,0.1,0.1),(0.15,0.9,0.12)]):
        r=int(min(w,h)*fr); cx,cy=int(w*fx),int(h*fy); dd.ellipse((cx-r,cy-r,cx+r,cy+r),fill=(255,255,255,20))
    im=Image.alpha_composite(im.convert("RGBA"),deco.filter(ImageFilter.GaussianBlur(8))).convert("RGB"); d=ImageDraw.Draw(im)
    sh=safe_h or h; cy=h//2; s=sh/315
    r=int(52*s); total=int(r*2+30*s+d.textlength("PAISA SMART",font=ImageFont.truetype(XB,int(64*s))))
    x0=w//2-total//2
    coin(d,x0+r,cy-int(18*s),r)
    d.text((x0+2*r+int(30*s),cy-int(18*s)),"PAISA SMART",font=ImageFont.truetype(XB,int(64*s)),fill="white",anchor="lm")
    if tag: d.text((w//2,cy+int(62*s)),"Money, career and freelancing tips for young Pakistanis",font=ImageFont.truetype(B,int(22*s)),fill=(235,245,240),anchor="mm")
    im.save(name,quality=92)
cover(1640,624,"fb_cover.jpg",safe_h=500)
cover(1600,400,"blog_header.jpg",safe_h=380)

