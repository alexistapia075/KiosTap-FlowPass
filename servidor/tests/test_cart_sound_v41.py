from pathlib import Path
WEB=Path(__file__).resolve().parents[1]/'web'
def test_operator_add_to_cart_has_success_only_sound():
 s=(WEB/'premium_online.js').read_text()
 assert "draftSave();render();notice('Producto añadido');window.KiosTapSound?.emit('cart');return}" in s
 assert "draftSave();refreshCartUI();window.KiosTapSound?.emit('cart');return;" in s
 # One emission for each independent action (quick-add and cart-add).
 assert s.count("window.KiosTapSound?.emit('cart')")==2

def test_customer_add_to_cart_has_success_only_sound():
 s=(WEB/'pedido.html').read_text()
 add=s.split("function addProductToCart(",1)[1].split("function render(",1)[0]
 sound="window.KiosTapSound?.emit('cart')"
 assert s.count(sound)==1
 assert add.index("if(S.pending)") < add.index("if(existing.quantity+quantity>99)") < add.index("save();render();") < add.index(sound)

def test_safari_resume_not_losing_early_cart_sound():
 s=(WEB/'visual_feedback_v4.js').read_text()
 assert "unlock().then(ok=>{if(ok)playReady(type,a)})" in s
 assert "if(type!=='cart')" in s
 assert "document.addEventListener('pointerdown',unlock" in s
 assert "if(!enabled||document.hidden||!patterns[type])return false" in s
