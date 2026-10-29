from pathlib import Path
WEB=Path(__file__).resolve().parents[1]/'web'
def test_operator_add_to_cart_has_success_only_sound():
 s=(WEB/'premium_online.js').read_text()
 assert "draftSave();render();notice('Producto añadido');window.KiosTapSound?.emit('cart');return}" in s
 assert s.count("window.KiosTapSound?.emit('cart')")==1

def test_customer_add_to_cart_has_success_only_sound():
 s=(WEB/'pedido.html').read_text()
 assert "save();render();window.KiosTapSound?.emit('cart');break" in s

def test_safari_resume_not_losing_early_cart_sound():
 s=(WEB/'visual_feedback_v4.js').read_text()
 assert "unlock().then(ok=>{if(ok)playReady(type,a)})" in s
 assert "if(type!=='cart')" in s
 assert "document.addEventListener('pointerdown',unlock" in s
 assert "if(!enabled||document.hidden||!patterns[type])return false" in s
