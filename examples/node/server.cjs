const http = require('node:http');
http.createServer((req,res) => {
  res.writeHead(req.url === '/health/' ? 200 : 404, {'Content-Type':'application/json'});
  res.end(JSON.stringify({ok:req.url === '/health/'}));
}).listen(Number(process.env.PORT || 8000),process.env.HOST || '0.0.0.0');
