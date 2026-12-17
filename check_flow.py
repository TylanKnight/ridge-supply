"""Exercise storefront handlers against real HTTP using a minimal DOM stand-in."""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import subprocess
from app import server

script = Path(__file__).with_name("index.html").read_text(encoding="utf-8-sig").split("<script>")[1].split("</script>")[0]
setup = """
const assert = require('node:assert/strict')
const elements = {}
const document = {querySelector(key){
 return elements[key] ||= {innerHTML:'',insertAdjacentHTML(_,s){this.innerHTML+=s},
 showModal(){this.open=true},close(){this.open=false}}
}}
const window = {addEventListener(){}}
const storage = new Map()
const localStorage = {getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v)}
const fetch = (path,data)=>globalThis.fetch(process.argv[2]+path,data)
"""
checks = """
async function test(){
 await start()
 assert.match($('#shop').innerHTML,/Summit Tee/)
 const add = k=>$('#shop').onclick({target:{dataset:{add:k}}})
 const click = (id,dataset={})=>content.onclick({target:{closest:()=>({id,dataset})}})
 add('shirt')
 add('scarf')
 $('#bag').onclick()
 await click('',{more:'shirt'})
 await click('review')
 assert.ok(content.innerHTML.includes('$52.48'))
 await click('pay')
 assert.equal($('#title').textContent,'Order confirmed')
 assert.equal($('#count').textContent,0)
 await historyView()
 assert.match(content.innerHTML,/Cancel order/)
 await click('',{cancel:'1'})
 assert.match(content.innerHTML,/Confirm refund/)
 await click('',{confirm:'1'})
 assert.equal($('#title').textContent,'Order cancelled')
 await historyView()
 assert.match(content.innerHTML,/Refund/)
 assert.doesNotMatch(content.innerHTML,/Cancel order/)
 clearTimeout(timer)
 console.log('PASS: catalog, quantities, checkout, order history and refund')
}
test().catch(e=>{console.error(e);process.exitCode=1})
"""
with TemporaryDirectory() as folder, server(folder + "/test.sqlite3", 0) as http:
    Thread(target=http.serve_forever, daemon=True).start()
    try:
        subprocess.run(["node", "-", f"http://127.0.0.1:{http.server_port}"],
                       input=(setup + script.split("start().catch")[0] + checks).encode(),
                       check=True, timeout=25)
    finally:
        http.shutdown()
