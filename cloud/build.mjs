import {readFileSync, mkdirSync} from 'node:fs';
import {build} from 'esbuild';
import {fileURLToPath} from 'node:url';
process.chdir(fileURLToPath(new URL('.',import.meta.url)));
const read=name=>readFileSync('../web/'+name,'utf8');
const css=['tokens','base','styles'].map(name=>read(name+'.css').replace(/^@import.*$/gm,'')).join('\n');
const page=read('index.html').replace('<body>','<body data-view="team">')
  .replace('Sample data','Private team')
  .replace('<link rel="stylesheet" href="styles.css">',()=>'<style>'+css+'</style>')
  .replace(/<script src="view.js".*<\/script>/,()=>'<script>'+read('view.js')+'\n'+read('team.js')+'</script>');
mkdirSync('../dist',{recursive:true});
await build({stdin:{contents:"import {fetchRequest} from './handler.mjs';const page="+JSON.stringify(page)+";export default {fetch(request){return fetchRequest(request,page)}}",resolveDir:process.cwd()},
  absWorkingDir:process.cwd(),bundle:true,platform:'node',format:'esm',target:'node24',minify:true,outfile:'../dist/index.mjs'});
