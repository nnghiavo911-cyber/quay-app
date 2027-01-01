# texture một viên gạch bông: màu trầm, có vân bột màu
from playwright.sync_api import sync_playwright
import math
S=1024
def petals(x,y):
    o=''
    for a in range(8): o+=f'<ellipse cx="{x+S*.165}" cy="{y}" rx="{S*.1}" ry="{S*.036}" fill="#d8cbb0" transform="rotate({a*45+22.5} {x} {y})"/>'
    return o
g=f'<rect width="{S}" height="{S}" fill="#d8cbb0"/>'
for x,y in((0,0),(S,0),(0,S),(S,S)):
    for r,c in((.47,'#8a9c8c'),(.405,'#d8cbb0'),(.385,'#8a9c8c'),(.37,'#d8cbb0'),(.31,'#b98a6c')): g+=f'<circle cx="{x}" cy="{y}" r="{S*r}" fill="{c}"/>'
    g+=petals(x,y)+f'<circle cx="{x}" cy="{y}" r="{S*.04}" fill="#5d6a62"/>'
for a in range(4): g+=f'<path transform="rotate({a*90} {S/2} {S/2})" d="M{S/2} {S/2}q{S*.1} {-S*.14} 0 {-S*.35}q{-S*.1} {S*.21} 0 {S*.35}z" fill="#5d6a62"/>'
g+=f'<rect x="{S*.45}" y="{S*.45}" width="{S*.1}" height="{S*.1}" transform="rotate(45 {S/2} {S/2})" fill="#b98a6c"/>'
with sync_playwright() as p:
    b=p.chromium.launch(executable_path='/usr/bin/google-chrome');q=b.new_page(viewport={'width':S,'height':S})
    q.set_content(f'<body style="margin:0"><svg width="{S}" height="{S}" style="display:block">{g}</svg>');q.screenshot(path='tile.png')
