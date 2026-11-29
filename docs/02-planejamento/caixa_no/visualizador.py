#!/usr/bin/env python3
"""Gera uma página HTML (visualizador.html) com as peças STL da caixa, para girar e aproximar no navegador.

Uso:  python3 visualizador.py [saida.html]      (padrão: visualizador.html nesta pasta; precisa só do Python)
A página embute os STL (base64), então é um arquivo único; precisa de internet só para carregar o three.js (jsDelivr).
Para atualizar depois de regenerar as peças com caixa_no.py, rode este script de novo.
"""
import base64
import json
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
PECAS = [
    # (arquivo, nome, cor, descrição)
    ("base", "Base", "#c9ced6", "Corpo da caixa: sensor na frente, abertura do USB-C, aba de abraçadeira e pilares dos 3 parafusos"),
    ("tampa", "Tampa única", "#6fa8dc", "Sem número (etiqueta adesiva). Bolsos dos ímãs, rebaixos das cabeças M4 e marcas de velcro; face de fora na mesa"),
    ("teste_inserto", "Teste do inserto M4", "#f6b26b", "Imprimir PRIMEIRO: 5 furos de 5,0 a 5,8 mm; o que prender o inserto sem rachar é o furo certo"),
    ("teste_usb", "Teste do USB-C", "#f6b26b", "Fatia com a abertura do USB-C e a aba da abraçadeira: confere o encaixe do seu cabo"),
    ("teste_sensor", "Teste do sensor", "#f6b26b", "Fatia com os dois furos do HC-SR04 (17,2 mm) e a faixa do conector"),
]

HTML = r"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Caixa do nó em 3D</title>
<style>
  :root{--bg:#eef0f3;--painel:#ffffff;--txt:#1d232b;--suave:#5b6673;--borda:#d7dce2;--acento:#2b6cb0}
  @media (prefers-color-scheme:dark){:root{--bg:#161a20;--painel:#1f252d;--txt:#e6eaf0;--suave:#9aa6b4;--borda:#323b46;--acento:#63a4ff}}
  *{box-sizing:border-box} html,body{height:100%;margin:0;background:var(--bg);color:var(--txt);font:14px/1.45 system-ui,Segoe UI,Roboto,sans-serif}
  #cena{position:fixed;inset:0}
  #painel{position:fixed;left:16px;top:16px;width:min(360px,calc(100vw - 32px));max-height:calc(100vh - 32px);overflow:auto;
          background:var(--painel);border:1px solid var(--borda);border-radius:12px;padding:14px 16px;box-shadow:0 4px 18px rgba(0,0,0,.12)}
  h1{font-size:16px;margin:0 0 2px} .sub{color:var(--suave);font-size:12px;margin:0 0 10px}
  .peca{display:flex;gap:8px;align-items:flex-start;padding:7px 0;border-top:1px solid var(--borda)}
  .peca input{margin-top:3px} .cor{width:10px;height:10px;border-radius:3px;display:inline-block;margin-right:6px}
  .peca b{font-weight:600} .peca small{display:block;color:var(--suave);font-size:12px}
  .botoes{display:flex;flex-wrap:wrap;gap:6px;margin:10px 0 4px}
  button{font:inherit;color:var(--txt);background:transparent;border:1px solid var(--borda);border-radius:8px;padding:5px 10px;cursor:pointer}
  button:hover{border-color:var(--acento);color:var(--acento)}
  label.op{display:flex;gap:6px;align-items:center;color:var(--suave);font-size:12px;margin-top:6px}
  details{margin-top:10px;border-top:1px solid var(--borda);padding-top:8px} summary{cursor:pointer;font-weight:600}
  table{border-collapse:collapse;width:100%;font-size:12px;margin-top:6px} td{padding:3px 0;border-bottom:1px solid var(--borda)} td:last-child{text-align:right}
  #dica{position:fixed;right:16px;bottom:12px;color:var(--suave);font-size:12px;background:var(--painel);border:1px solid var(--borda);border-radius:8px;padding:6px 10px}
  #erro{color:#c0392b;font-size:13px;margin-top:8px;display:none}
</style></head>
<body>
<div id="cena"></div>
<div id="painel">
  <h1>Caixa do nó (v5.1, M4 × 8 mm)</h1>
  <p class="sub">Peças na posição de impressão. Arraste para girar, role para aproximar, botão direito para mover.</p>
  <div id="lista"></div>
  <div class="botoes">
    <button data-v="iso">Isométrica</button><button data-v="cima">De cima</button><button data-v="frente">De lado</button><button data-v="ajustar">Ajustar</button>
  </div>
  <label class="op"><input type="checkbox" id="arestas" checked> mostrar arestas</label>
  <label class="op"><input type="checkbox" id="transp"> peças translúcidas</label>
  <details open><summary>Medidas e fixação</summary>
    <table>
      <tr><td>Caixa montada</td><td>120 × 43,5 × 30 mm</td></tr>
      <tr><td>Fixador</td><td>parafuso M4 × 8 mm (cabeça abaulada)</td></tr>
      <tr><td>Furo do inserto (típico)</td><td>5,4 mm, confirmar no teste</td></tr>
      <tr><td>Furo passante da tampa</td><td>4,6 mm</td></tr>
      <tr><td>Rebaixo da cabeça</td><td>Ø 8,4 × 3,4 mm</td></tr>
      <tr><td>Engate no inserto</td><td>6,8 mm</td></tr>
      <tr><td>Abertura do USB-C</td><td>14,5 × 14,5 mm (com telhado 45°)</td></tr>
      <tr><td>Furos do sensor</td><td>2 × Ø 17,2 mm</td></tr>
      <tr><td>Ímãs (na tampa)</td><td>2 × Ø 10 × 2 mm</td></tr>
    </table>
    <p class="sub" style="margin-top:8px">Ordem: imprimir os 3 testes primeiro; a base e a tampa só depois de o inserto M4 encaixar.</p>
  </details>
  <div id="erro"></div>
</div>
<div id="dica">v5.1 · valores de furo típicos de M4, a confirmar com a peça de teste</div>
<script src="https://cdn.jsdelivr.net/npm/three@0.128.0/build/three.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/three@0.128.0/examples/js/controls/OrbitControls.js"></script>
<script>
const PECAS = __PECAS__;
function aviso(t){const e=document.getElementById('erro');e.style.display='block';e.textContent=t;}
if(typeof THREE==='undefined'){aviso('Não consegui carregar o three.js (sem internet?). Conecte-se e recarregue a página.');}
else{
  const ab = s => {const b=atob(s), n=b.length, u=new Uint8Array(n); for(let i=0;i<n;i++)u[i]=b.charCodeAt(i); return u.buffer;};
  function lerSTL(buf){                      // STL binário: 80 bytes de cabeçalho, uint32 de triângulos, 50 bytes por triângulo
    const dv=new DataView(buf), n=dv.getUint32(80,true), pos=new Float32Array(n*9);
    for(let i=0;i<n;i++){const o=84+i*50; for(let k=0;k<9;k++) pos[i*9+k]=dv.getFloat32(o+12+k*4,true);}
    const g=new THREE.BufferGeometry(); g.setAttribute('position',new THREE.BufferAttribute(pos,3)); g.computeVertexNormals(); g.computeBoundingBox(); return g;
  }
  const el=document.getElementById('cena');
  const cena=new THREE.Scene();
  const cam=new THREE.PerspectiveCamera(40,innerWidth/innerHeight,1,5000); cam.up.set(0,0,1);
  const rd=new THREE.WebGLRenderer({antialias:true,alpha:true}); rd.setPixelRatio(Math.min(devicePixelRatio,2)); rd.setSize(innerWidth,innerHeight); el.appendChild(rd.domElement);
  const ctl=new THREE.OrbitControls(cam,rd.domElement); ctl.enableDamping=true;
  cena.add(new THREE.AmbientLight(0xffffff,0.62));
  const l1=new THREE.DirectionalLight(0xffffff,0.75); l1.position.set(120,-200,260); cena.add(l1);
  const l2=new THREE.DirectionalLight(0xffffff,0.35); l2.position.set(-150,160,80); cena.add(l2);
  const grupo=new THREE.Group(); cena.add(grupo);
  const itens=[];
  // layout: fileira 1 = base e tampa lado a lado; fileira 2 = os 3 testes
  const lin1=['base','tampa'], gap=16; let x1=0,x2=0,y2=-70;
  PECAS.forEach(p=>{
    const g=lerSTL(ab(p.b64)), b=g.boundingBox, w=b.max.x-b.min.x, d=b.max.y-b.min.y;
    const mat=new THREE.MeshStandardMaterial({color:p.cor,roughness:.55,metalness:.05,side:THREE.DoubleSide,transparent:false,opacity:1});
    const m=new THREE.Mesh(g,mat);
    const ar=new THREE.LineSegments(new THREE.EdgesGeometry(g,28),new THREE.LineBasicMaterial({color:0x222a33,transparent:true,opacity:.55}));
    const par=new THREE.Group(); par.add(m); par.add(ar);
    const primeira=lin1.includes(p.id);
    const px=(primeira?x1:x2)-b.min.x, py=(primeira?0:y2)-b.min.y;
    par.position.set(px,py,-b.min.z); if(primeira)x1+=w+gap; else x2+=w+gap;
    grupo.add(par); itens.push({p,par,m,ar,mat});
  });
  // lista no painel
  const lista=document.getElementById('lista');
  itens.forEach(it=>{
    const d=document.createElement('div'); d.className='peca';
    d.innerHTML='<input type="checkbox" checked><div><b><span class="cor" style="background:'+it.p.cor+'"></span>'+it.p.nome+'</b><small>'+it.p.desc+'</small></div>';
    d.querySelector('input').addEventListener('change',e=>{it.par.visible=e.target.checked;});
    lista.appendChild(d);
  });
  document.getElementById('arestas').addEventListener('change',e=>itens.forEach(i=>i.ar.visible=e.target.checked));
  document.getElementById('transp').addEventListener('change',e=>itens.forEach(i=>{i.mat.transparent=e.target.checked;i.mat.opacity=e.target.checked?.5:1;i.mat.needsUpdate=true;}));
  function ajustar(dir){
    const box=new THREE.Box3().setFromObject(grupo), c=box.getCenter(new THREE.Vector3()), s=box.getSize(new THREE.Vector3());
    const r=Math.max(s.x,s.y,s.z)*1.15/Math.tan(cam.fov*Math.PI/360)/2*1.6;
    const d={iso:[.9,-1.15,.9],cima:[0,-.001,1.6],frente:[0,-1.7,.25]}[dir]||[.9,-1.15,.9], n=new THREE.Vector3(...d).normalize();
    cam.position.copy(c).addScaledVector(n,r); ctl.target.copy(c); cam.lookAt(c); ctl.update();
  }
  document.querySelectorAll('button[data-v]').forEach(b=>b.addEventListener('click',()=>ajustar(b.dataset.v==='ajustar'?'iso':b.dataset.v)));
  ajustar('iso');
  addEventListener('resize',()=>{cam.aspect=innerWidth/innerHeight;cam.updateProjectionMatrix();rd.setSize(innerWidth,innerHeight);});
  (function anima(){requestAnimationFrame(anima);ctl.update();rd.render(cena,cam);})();
}
</script></body></html>
"""


def main():
    saida = Path(sys.argv[1]) if len(sys.argv) > 1 else AQUI / "visualizador.html"
    pecas = []
    for arq, nome, cor, desc in PECAS:
        caminho = AQUI / f"{arq}.stl"
        if not caminho.exists():
            sys.exit(f"falta {caminho.name}: rode caixa_no.py antes")
        pecas.append({"id": arq, "nome": nome, "cor": cor, "desc": desc,
                      "b64": base64.b64encode(caminho.read_bytes()).decode("ascii")})
    saida.write_text(HTML.replace("__PECAS__", json.dumps(pecas, ensure_ascii=False)), encoding="utf-8")
    print(f"gerado {saida} ({saida.stat().st_size / 1024:.0f} KB, {len(pecas)} peças)")


if __name__ == "__main__":
    main()
