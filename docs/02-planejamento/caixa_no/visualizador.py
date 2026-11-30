#!/usr/bin/env python3
"""Gera uma página HTML (visualizador.html) para ver a caixa em 3D no navegador.

Uso:  python3 visualizador.py [saida.html]      (padrão: visualizador.html nesta pasta; precisa só do Python)
Mostra a caixa FECHADA, vista POR DENTRO (translúcida), ABERTA (sem tampa), EXPLODIDA, só os COMPONENTES e as PEÇAS PARA IMPRIMIR,
com um corte ajustável. Os modelos da montagem (tampa na posição montada, componentes e parafusos) vêm da pasta montagem/, que o
caixa_no.py gera; eles servem só para visualizar, NÃO para imprimir. A página embute tudo (base64) num arquivo único e só precisa
de internet para carregar o three.js (jsDelivr). Depois de regenerar as peças com caixa_no.py, rode este script de novo.
"""
import base64
import json
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
MONT = AQUI / "montagem"

# peças para imprimir (na posição de impressão)
IMPRESSAO = [
    ("base", "Base", "#c9ced6", "Corpo da caixa: sensor na frente, abertura do USB-C (teto reto, pede suporte), aba da abraçadeira e pilares dos 3 parafusos"),
    ("tampa", "Tampa única", "#6fa8dc", "Sem número (etiqueta adesiva). Bolsos dos ímãs, rebaixos das cabeças M4 e marcas de velcro; face de fora na mesa"),
    ("teste_inserto", "Teste do inserto M4", "#f6b26b", "Imprimir PRIMEIRO: 5 furos de 5,0 a 5,8 mm; o que prender o inserto sem rachar é o furo certo"),
    ("teste_usb", "Teste do USB-C", "#f6b26b", "Fatia com a abertura do USB-C (teto reto: ligar o SUPORTE do fatiador) e a aba da abraçadeira: confere o encaixe do seu cabo"),
    ("teste_sensor", "Teste do sensor", "#f6b26b", "Fatia com os dois furos do HC-SR04 (16,4 mm) e a faixa do conector"),
]

# montagem: (arquivo dentro de montagem/ ou base, nome, cor, grupo, sobe_na_explosao, opacidade)
CORES = {"placa_perfurada": "#2e8b57", "esp_pcb": "#243b6b", "usb_c_esp": "#9aa0a6", "c1": "#2f6fb5", "sensor_pcb": "#1d63c4",
         "cilindro_1": "#c8ccd0", "cilindro_2": "#c8ccd0", "plugue_usb": "#e8731a", "conector_sensor": "#8e44ad",
         "ima_1": "#b02a2a", "ima_2": "#b02a2a", "led_rgb": "#f1c40f"}
NOMES = {"placa_perfurada": "Placa perfurada", "esp_pcb": "ESP32-C6 (placa)", "usb_c_esp": "Conector USB-C da ESP", "c1": "Capacitor C1",
         "sensor_pcb": "Sensor HC-SR04 (placa)", "cilindro_1": "Sensor: cilindro 1", "cilindro_2": "Sensor: cilindro 2",
         "plugue_usb": "Plugue USB-C", "conector_sensor": "Conector do sensor", "ima_1": "Ímã 1", "ima_2": "Ímã 2", "led_rgb": "LED RGB"}

HTML = r"""<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Caixa do nó em 3D</title>
<style>
  :root{--bg:#eef0f3;--painel:#ffffff;--txt:#1d232b;--suave:#5b6673;--borda:#d7dce2;--acento:#2b6cb0}
  @media (prefers-color-scheme:dark){:root{--bg:#161a20;--painel:#1f252d;--txt:#e6eaf0;--suave:#9aa6b4;--borda:#323b46;--acento:#63a4ff}}
  *{box-sizing:border-box} html,body{height:100%;margin:0;background:var(--bg);color:var(--txt);font:14px/1.45 system-ui,Segoe UI,Roboto,sans-serif}
  #cena{position:fixed;inset:0}
  #painel{position:fixed;left:16px;top:16px;width:min(370px,calc(100vw - 32px));max-height:calc(100vh - 32px);overflow:auto;
          background:var(--painel);border:1px solid var(--borda);border-radius:12px;padding:14px 16px;box-shadow:0 4px 18px rgba(0,0,0,.12)}
  h1{font-size:16px;margin:0 0 2px} .sub{color:var(--suave);font-size:12px;margin:0 0 8px}
  .modos{display:grid;grid-template-columns:1fr 1fr;gap:6px;margin:8px 0}
  button{font:inherit;color:var(--txt);background:transparent;border:1px solid var(--borda);border-radius:8px;padding:6px 8px;cursor:pointer;text-align:left}
  button:hover{border-color:var(--acento)} button.ativo{border-color:var(--acento);background:rgba(43,108,176,.12);color:var(--acento);font-weight:600}
  .peca{display:flex;gap:8px;align-items:flex-start;padding:5px 0;border-top:1px solid var(--borda)}
  .peca input{margin-top:3px} .cor{width:10px;height:10px;border-radius:3px;display:inline-block;margin-right:6px}
  .peca b{font-weight:600} .peca small{display:block;color:var(--suave);font-size:12px}
  .ctl{display:flex;gap:8px;align-items:center;margin:6px 0;color:var(--suave);font-size:12px} .ctl input[type=range]{flex:1}
  select{font:inherit;color:var(--txt);background:var(--painel);border:1px solid var(--borda);border-radius:6px;padding:2px 4px}
  label.op{display:flex;gap:6px;align-items:center;color:var(--suave);font-size:12px;margin-top:4px}
  details{margin-top:10px;border-top:1px solid var(--borda);padding-top:8px} summary{cursor:pointer;font-weight:600}
  table{border-collapse:collapse;width:100%;font-size:12px;margin-top:6px} td{padding:3px 0;border-bottom:1px solid var(--borda)} td:last-child{text-align:right}
  .vistas{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0}
  #dica{position:fixed;right:16px;bottom:12px;color:var(--suave);font-size:12px;background:var(--painel);border:1px solid var(--borda);border-radius:8px;padding:6px 10px}
  #erro{color:#c0392b;font-size:13px;margin-top:8px;display:none}
</style></head>
<body>
<div id="cena"></div>
<div id="painel">
  <h1>Caixa do nó (v5.1, M4 × 8 mm)</h1>
  <p class="sub">Arraste para girar, role para aproximar, botão direito para mover.</p>
  <div class="modos" id="modos"></div>
  <div class="vistas"><button data-v="iso">Isométrica</button><button data-v="cima">De cima</button><button data-v="frente">De lado</button><button data-v="ajustar">Ajustar</button></div>
  <div class="ctl" id="ctlExp">Explodir <input type="range" id="exp" min="0" max="60" value="0"><span id="expv">0 mm</span></div>
  <div class="ctl">Corte <select id="eixo"><option value="">sem corte</option><option value="x">no comprimento (x)</option><option value="y">na largura (y)</option><option value="z">na profundidade (z)</option></select>
    <input type="range" id="corte" min="0" max="100" value="50" disabled></div>
  <label class="op"><input type="checkbox" id="arestas" checked> mostrar arestas da caixa</label>
  <label class="op"><input type="checkbox" id="transp"> caixa translúcida</label>
  <details open id="detM"><summary>Peças da montagem</summary><div id="listaM"></div></details>
  <details id="detI"><summary>Peças para imprimir</summary><div id="listaI"></div></details>
  <details><summary>Medidas e fixação</summary>
    <table>
      <tr><td>Caixa montada</td><td>120 × 43,5 × 30 mm</td></tr>
      <tr><td>Fixador</td><td>parafuso M4 × 8 mm (cabeça abaulada)</td></tr>
      <tr><td>Furo do inserto</td><td>5,2 mm (testado: 5,4 coube, 5,2 fica mais justo com ferro quente)</td></tr>
      <tr><td>Furo passante da tampa</td><td>4,6 mm</td></tr>
      <tr><td>Rebaixo da cabeça</td><td>Ø 8,4 × 3,4 mm</td></tr>
      <tr><td>Engate no inserto</td><td>6,8 mm</td></tr>
      <tr><td>Abertura do USB-C</td><td>13,0 × 9,0 mm, teto reto (cabos de até 12,15 × 6,45 mm)</td></tr>
      <tr><td>Suporte do fatiador</td><td>só no teto da abertura do USB-C</td></tr>
      <tr><td>Furos do sensor</td><td>2 × Ø 16,4 mm (redondos)</td></tr>
      <tr><td>Ímãs (na tampa)</td><td>2 × Ø 10 × 2 mm</td></tr>
    </table>
    <p class="sub" style="margin-top:8px">Ordem de impressão: os 3 testes primeiro; base e tampa só depois de o inserto M4 encaixar.</p>
  </details>
  <div id="erro"></div>
</div>
<div id="dica">v5.1 · parafusos e componentes são só para visualizar (não imprimir)</div>
<script src="https://cdn.jsdelivr.net/npm/three@0.128.0/build/three.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/three@0.128.0/examples/js/controls/OrbitControls.js"></script>
<script>
const IMPRESSAO = __IMPRESSAO__;
const MONTAGEM = __MONTAGEM__;
function aviso(t){const e=document.getElementById('erro');e.style.display='block';e.textContent=t;}
if(typeof THREE==='undefined'){aviso('Não consegui carregar o three.js (sem internet?). Conecte-se e recarregue a página.');}
else{
  const ab=s=>{const b=atob(s),n=b.length,u=new Uint8Array(n);for(let i=0;i<n;i++)u[i]=b.charCodeAt(i);return u.buffer;};
  function lerSTL(buf){                      // STL binário: 80 bytes de cabeçalho, uint32 de triângulos, 50 bytes por triângulo
    const dv=new DataView(buf),n=dv.getUint32(80,true),pos=new Float32Array(n*9);
    for(let i=0;i<n;i++){const o=84+i*50;for(let k=0;k<9;k++)pos[i*9+k]=dv.getFloat32(o+12+k*4,true);}
    const g=new THREE.BufferGeometry();g.setAttribute('position',new THREE.BufferAttribute(pos,3));g.computeVertexNormals();g.computeBoundingBox();return g;
  }
  const el=document.getElementById('cena');
  const cena=new THREE.Scene();
  const cam=new THREE.PerspectiveCamera(40,innerWidth/innerHeight,1,5000);cam.up.set(0,0,1);
  const rd=new THREE.WebGLRenderer({antialias:true,alpha:true});rd.setPixelRatio(Math.min(devicePixelRatio,2));rd.setSize(innerWidth,innerHeight);el.appendChild(rd.domElement);
  const ctl=new THREE.OrbitControls(cam,rd.domElement);ctl.enableDamping=true;
  cena.add(new THREE.AmbientLight(0xffffff,0.62));
  const l1=new THREE.DirectionalLight(0xffffff,0.75);l1.position.set(120,-200,260);cena.add(l1);
  const l2=new THREE.DirectionalLight(0xffffff,0.35);l2.position.set(-150,160,80);cena.add(l2);
  const plano=new THREE.Plane(new THREE.Vector3(1,0,0),0);

  // ---- montagem (coordenadas absolutas: a tampa já vem na posição montada)
  const gM=new THREE.Group();cena.add(gM);const itensM=[];
  MONTAGEM.forEach(p=>{
    const g=lerSTL(ab(p.b64));
    const mat=new THREE.MeshStandardMaterial({color:p.cor,roughness:.55,metalness:p.grupo==='parafuso'?.6:.05,side:THREE.DoubleSide,transparent:false,opacity:1});
    const m=new THREE.Mesh(g,mat);const par=new THREE.Group();par.add(m);
    let ar=null;if(p.grupo==='caixa'||p.grupo==='tampa'){ar=new THREE.LineSegments(new THREE.EdgesGeometry(g,28),new THREE.LineBasicMaterial({color:0x222a33,transparent:true,opacity:.5}));par.add(ar);}
    gM.add(par);itensM.push({p,par,m,mat,ar});
  });
  // ---- peças para imprimir (cada uma encostada em z=0; dispostas em fileiras)
  const gI=new THREE.Group();cena.add(gI);const itensI=[];let x1=0,x2=0;const gap=16,y2=-70;
  IMPRESSAO.forEach(p=>{
    const g=lerSTL(ab(p.b64)),b=g.boundingBox,w=b.max.x-b.min.x;
    const mat=new THREE.MeshStandardMaterial({color:p.cor,roughness:.55,metalness:.05,side:THREE.DoubleSide});
    const m=new THREE.Mesh(g,mat),ar=new THREE.LineSegments(new THREE.EdgesGeometry(g,28),new THREE.LineBasicMaterial({color:0x222a33,transparent:true,opacity:.5}));
    const par=new THREE.Group();par.add(m);par.add(ar);const prim=(p.id==='base'||p.id==='tampa');
    par.position.set((prim?x1:x2)-b.min.x,(prim?0:y2)-b.min.y,-b.min.z);if(prim)x1+=w+gap;else x2+=w+gap;
    gI.add(par);itensI.push({p,par,m,mat,ar});
  });

  // ---- estado e controles
  let modo='fechada';
  const MODOS=[['fechada','Fechada'],['dentro','Fechada, por dentro'],['aberta','Aberta (sem tampa)'],['explodida','Explodida'],['componentes','Só componentes'],['imprimir','Peças para imprimir']];
  const boxModos=document.getElementById('modos');
  MODOS.forEach(([id,nome])=>{const b=document.createElement('button');b.textContent=nome;b.dataset.m=id;b.addEventListener('click',()=>aplicar(id));boxModos.appendChild(b);});
  const listaM=document.getElementById('listaM'),listaI=document.getElementById('listaI');
  itensM.forEach(it=>{const d=document.createElement('div');d.className='peca';
    d.innerHTML='<input type="checkbox" checked><div><b><span class="cor" style="background:'+it.p.cor+'"></span>'+it.p.nome+'</b></div>';
    d.querySelector('input').addEventListener('change',e=>{it.par.visible=e.target.checked;});it.cb=d.querySelector('input');listaM.appendChild(d);});
  itensI.forEach(it=>{const d=document.createElement('div');d.className='peca';
    d.innerHTML='<input type="checkbox" checked><div><b><span class="cor" style="background:'+it.p.cor+'"></span>'+it.p.nome+'</b><small>'+it.p.desc+'</small></div>';
    d.querySelector('input').addEventListener('change',e=>{it.par.visible=e.target.checked;});listaI.appendChild(d);});
  const ex=document.getElementById('exp'),exv=document.getElementById('expv');
  function explodir(){const d=+ex.value;exv.textContent=d+' mm';itensM.forEach(it=>{it.par.position.z=it.p.sobe?d:0;});}
  ex.addEventListener('input',explodir);
  function translucida(on){itensM.forEach(it=>{if(it.p.grupo==='caixa'||it.p.grupo==='tampa'){it.mat.transparent=on;it.mat.opacity=on?.2:1;it.mat.depthWrite=!on;it.mat.needsUpdate=true;}});document.getElementById('transp').checked=on;}
  document.getElementById('transp').addEventListener('change',e=>translucida(e.target.checked));
  document.getElementById('arestas').addEventListener('change',e=>{itensM.forEach(i=>{if(i.ar)i.ar.visible=e.target.checked;});itensI.forEach(i=>i.ar.visible=e.target.checked);});
  const eixo=document.getElementById('eixo'),cs=document.getElementById('corte');
  function cortar(){
    if(!eixo.value){rd.clippingPlanes=[];cs.disabled=true;return;}
    cs.disabled=false;const box=new THREE.Box3().setFromObject(gM.visible?gM:gI),ax=eixo.value,i={x:0,y:1,z:2}[ax];
    const mn=box.min.getComponent(i),mx=box.max.getComponent(i),pos=mn+(mx-mn)*cs.value/100;
    const n=new THREE.Vector3();n.setComponent(i,-1);plano.normal.copy(n);plano.constant=pos;rd.clippingPlanes=[plano];   // mantém o lado de x menor que a posição
  }
  eixo.addEventListener('change',cortar);cs.addEventListener('input',cortar);
  function ajustar(dir){
    const box=new THREE.Box3();(gM.visible?gM:gI).children.forEach(c=>{if(c.visible)box.expandByObject(c);});
    if(box.isEmpty())return;const c=box.getCenter(new THREE.Vector3()),s=box.getSize(new THREE.Vector3());
    const r=Math.max(s.x,s.y,s.z)*1.15/Math.tan(cam.fov*Math.PI/360)/2*1.6;
    const d={iso:[.9,-1.15,.9],cima:[0,-.001,1.6],frente:[0,-1.7,.25]}[dir]||[.9,-1.15,.9],n=new THREE.Vector3(...d).normalize();
    cam.position.copy(c).addScaledVector(n,r);ctl.target.copy(c);cam.lookAt(c);ctl.update();
  }
  document.querySelectorAll('button[data-v]').forEach(b=>b.addEventListener('click',()=>ajustar(b.dataset.v==='ajustar'?'iso':b.dataset.v)));
  function aplicar(m){
    modo=m;const impr=(m==='imprimir');gM.visible=!impr;gI.visible=impr;
    document.getElementById('detM').open=!impr;document.getElementById('detI').open=impr;
    document.getElementById('ctlExp').style.display=impr?'none':'flex';
    const mostra=(it,v)=>{it.par.visible=v;if(it.cb)it.cb.checked=v;};
    itensM.forEach(it=>{
      const g=it.p.grupo;let v=true;
      if(m==='fechada')v=(g==='caixa'||g==='tampa'||g==='parafuso');
      else if(m==='aberta')v=(g==='caixa'||g==='interno');
      else if(m==='componentes')v=(g==='interno'||g==='ima');
      mostra(it,v);
    });
    translucida(m==='dentro');ex.value=(m==='explodida')?45:0;explodir();
    document.querySelectorAll('#modos button').forEach(b=>b.classList.toggle('ativo',b.dataset.m===m));
    cortar();ajustar('iso');
  }
  addEventListener('resize',()=>{cam.aspect=innerWidth/innerHeight;cam.updateProjectionMatrix();rd.setSize(innerWidth,innerHeight);});
  aplicar('fechada');
  (function anima(){requestAnimationFrame(anima);ctl.update();rd.render(cena,cam);})();
}
</script></body></html>
"""


def b64(caminho):
    return base64.b64encode(caminho.read_bytes()).decode("ascii")


def main():
    saida = Path(sys.argv[1]) if len(sys.argv) > 1 else AQUI / "visualizador.html"
    impressao = []
    for arq, nome, cor, desc in IMPRESSAO:
        caminho = AQUI / f"{arq}.stl"
        if not caminho.exists():
            sys.exit(f"falta {caminho.name}: rode caixa_no.py antes")
        impressao.append({"id": arq, "nome": nome, "cor": cor, "desc": desc, "b64": b64(caminho)})

    montagem = []
    if not MONT.exists():
        sys.exit("falta a pasta montagem/: rode caixa_no.py antes")
    # grupo: caixa (base), tampa, interno (componentes), ima (sobe com a tampa), parafuso (sobe com a tampa)
    montagem.append({"id": "base", "nome": "Base", "cor": "#c9ced6", "grupo": "caixa", "sobe": False, "b64": b64(AQUI / "base.stl")})
    montagem.append({"id": "tampa", "nome": "Tampa", "cor": "#6fa8dc", "grupo": "tampa", "sobe": True, "b64": b64(MONT / "tampa.stl")})
    for arq in sorted(MONT.glob("comp_*.stl")):
        nome = arq.stem[len("comp_"):]
        ima = nome.startswith("ima_")
        montagem.append({"id": nome, "nome": NOMES.get(nome, nome), "cor": CORES.get(nome, "#8e44ad"),
                         "grupo": "ima" if ima else "interno", "sobe": ima, "b64": b64(arq)})
    for arq in sorted(MONT.glob("parafuso_*.stl")):
        n = arq.stem.split("_")[1]
        montagem.append({"id": arq.stem, "nome": f"Parafuso M4 × 8 ({n})", "cor": "#9aa6b4", "grupo": "parafuso", "sobe": True, "b64": b64(arq)})

    html = HTML.replace("__IMPRESSAO__", json.dumps(impressao, ensure_ascii=False)).replace("__MONTAGEM__", json.dumps(montagem, ensure_ascii=False))
    saida.write_text(html, encoding="utf-8")
    print(f"gerado {saida} ({saida.stat().st_size / 1024:.0f} KB, {len(montagem)} itens na montagem, {len(impressao)} peças para imprimir)")


if __name__ == "__main__":
    main()
