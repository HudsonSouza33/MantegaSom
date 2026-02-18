import requests
from flask import Flask, render_template, request, jsonify
from flask_socketio import SocketIO, emit
from flask_cors import CORS

app = Flask(__name__)
app.config['SECRET_KEY'] = 'segredo_jukebox'
CORS(app)
socketio = SocketIO(app, cors_allowed_origins="*")

# --- CONFIGURAÇÕES ---
# Substitua pela sua chave real se for mudar
YOUTUBE_API_KEY = "AIzaSyCzzk2VBI68vZWQU295TmBUoVDU65xx5Rg" 

# Estruturas de Dados
usuarios_bloqueados = set()
fila_vip = []   # Prioridade Alta
fila_comum = [] # Prioridade Baixa

# --- ROTAS DE PÁGINAS ---
@app.route('/')
def index():
    return render_template('tv.html')

@app.route('/controle')
def controle():
    return render_template('controle.html')

@app.route('/admin')
def admin():
    return render_template('admin.html')

# --- API DE BUSCA DO YOUTUBE ---
@app.route('/buscar', methods=['POST'])
def buscar():
    dados = request.get_json()
    termo = dados.get('query')
    print(f"🔎 Buscando: {termo}")

    url = "https://www.googleapis.com/youtube/v3/search"
    params = {
        'part': 'snippet',
        'q': termo,
        'type': 'video',
        'maxResults': 5, # Retorna 5 opções
        'key': YOUTUBE_API_KEY
    }
    
    try:
        response = requests.get(url, params=params)
        res_data = response.json()
        
        resultados = []
        if response.status_code == 200 and 'items' in res_data:
            for item in res_data['items']:
                if 'videoId' in item['id']:
                    resultados.append({
                        'id': item['id']['videoId'],
                        'titulo': item['snippet']['title'],
                        'thumb': item['snippet']['thumbnails']['medium']['url'],
                        'canal': item['snippet']['channelTitle']
                    })
            return jsonify({'sucesso': True, 'lista': resultados})
        else:
            return jsonify({'sucesso': False, 'erro': 'Nada encontrado'})
    except Exception as e:
        return jsonify({'sucesso': False, 'erro': str(e)})

# --- SOCKETS (COMUNICAÇÃO REAL-TIME) ---

@socketio.on('enviar_escolha')
def handle_escolha(data):
    ip = request.remote_addr
    eh_vip = data.get('vip', False)
    
    # Bloqueio para usuários Grátis
    if not eh_vip and ip in usuarios_bloqueados:
        emit('status', {'msg': 'Aguarde a próxima rodada ou use o VIP!', 'tipo': 'erro'})
        return

    nova_musica = {
        'video_id': data['video_id'], 
        'titulo': data['titulo'], 
        'vip': eh_vip
    }
    
    if eh_vip:
        fila_vip.append(nova_musica)
        print(f"💰 VIP Recebido: {data['titulo']}")
        emit('status', {'msg': '💎 Confirmado! Sua música vai tocar já!', 'tipo': 'sucesso'})
    else:
        fila_comum.append(nova_musica)
        print(f"🎵 Comum Recebido: {data['titulo']}")
        usuarios_bloqueados.add(ip)
        emit('status', {'msg': 'Adicionado à fila de espera.', 'tipo': 'sucesso'})
    
    # Atualiza todos
    socketio.emit('atualizar_filas', {
        'vip': fila_vip, 
        'comum': fila_comum, 
        'novo_pedido_vip': eh_vip
    })

@socketio.on('tocar_proxima_da_fila')
def remover_primeira():
    global fila_vip, fila_comum
    
    # Remove da lista correta (VIP tem prioridade)
    if len(fila_vip) > 0:
        musica = fila_vip.pop(0)
        print(f"▶️ Tocando VIP: {musica['titulo']}")
    elif len(fila_comum) > 0:
        musica = fila_comum.pop(0)
        print(f"▶️ Tocando Comum: {musica['titulo']}")
        
    socketio.emit('atualizar_filas', {'vip': fila_vip, 'comum': fila_comum})

# --- COMANDOS DO ADMIN ---
@socketio.on('comando_admin')
def admin_control(data):
    acao = data['acao']
    print(f"👮 Admin comandou: {acao}")

    if acao == 'pular':
        socketio.emit('admin_forcar_pular')
    
    elif acao == 'liberar':
        usuarios_bloqueados.clear()
        socketio.emit('liberar_usuario')
    
    elif acao == 'limpar':
        global fila_vip, fila_comum
        fila_vip = []
        fila_comum = []
        socketio.emit('atualizar_filas', {'vip': [], 'comum': []})

    elif acao == 'playpause':
        socketio.emit('admin_play_pause')

@socketio.on('aviso_tocando_agora')
def repassar_titulo(titulo):
    socketio.emit('notificar_admin_tocando', titulo)

if __name__ == '__main__':
    # Host 0.0.0.0 permite acesso externo na rede
    socketio.run(app, host='0.0.0.0', port=5000, debug=True)