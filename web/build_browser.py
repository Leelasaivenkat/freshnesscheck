"""Build fully standalone browser artifact from readable original sources."""
import json
from pathlib import Path
root=Path(__file__).resolve().parents[1];w=root/'web';sample={'config':(root/'examples/config.json').read_text(),'asOf':'2026-12-30T12:00:00Z','inputs':[{'name':p.name,'text':p.read_text()} for p in [root/'examples/storefront.csv',root/'examples/catalogue.csv',root/'examples/partner.csv']]}
html=(w/'index.template.html').read_text().replace('/*__CORE__*/',(w/'core.js').read_text()).replace('/*__APP__*/',(w/'app.js').read_text()).replace('/*__SAMPLE__*/','globalThis.FreshnessSample='+json.dumps(sample,ensure_ascii=True).replace('<','\\u003c')+';');(root/'freshnesscheck.html').write_text(html);print('Standalone HTML:',len(html.encode()),'bytes')
