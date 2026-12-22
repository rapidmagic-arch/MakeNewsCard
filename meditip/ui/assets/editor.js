/* Application bootstrap: all screen modules have initialized. */
setInterval(pollAiJob,2500);
Promise.all([loadSources(),load(),loadSettings(),pollCollection(),pollAiJob(),loadLibrary()]).catch(e=>{$('feedback').textContent=e.message});setInterval(pollCollection,1800);
