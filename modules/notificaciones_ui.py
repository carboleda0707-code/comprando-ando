import streamlit.components.v1 as components


def render_live_notifications_widget(api_url: str):
    widget_html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <script src="https://cdn.jsdelivr.net/npm/canvas-confetti@1.6.0/dist/confetti.browser.min.js"></script>
    </head>
    <body>
        <script>
            (function() {{
                const parentDoc = window.parent.document;
                const originalTitle = parentDoc.title;
                let flashTimer = null;

                if (!parentDoc.getElementById('sound-cash')) {{
                    const audioTag = parentDoc.createElement('audio');
                    audioTag.id = 'sound-cash';
                    audioTag.preload = 'auto';
                    audioTag.innerHTML = '<source src="https://assets.mixkit.co/active_storage/sfx/2869/2869-preview.mp3" type="audio/mpeg">';
                    parentDoc.body.appendChild(audioTag);
                }}

                function reproducirRespaldoWebAudio() {{
                    try {{
                        const AudioCtx = window.parent.AudioContext || window.parent.webkitAudioContext || window.AudioContext || window.webkitAudioContext;
                        if (!AudioCtx) return;
                        const ctx = new AudioCtx();
                        [783.99, 1046.50].forEach((freq, idx) => {{
                            const osc = ctx.createOscillator();
                            const gain = ctx.createGain();
                            osc.type = 'triangle';
                            osc.frequency.value = freq;
                            const start = ctx.currentTime + idx * 0.14;
                            gain.gain.setValueAtTime(0.001, start);
                            gain.gain.exponentialRampToValueAtTime(0.22, start + 0.02);
                            gain.gain.exponentialRampToValueAtTime(0.001, start + 0.13);
                            osc.connect(gain);
                            gain.connect(ctx.destination);
                            osc.start(start);
                            osc.stop(start + 0.14);
                        }});
                    }} catch (e) {{}}
                }}

                let ultimoIdConocido = null;
                const apiUrl = "{api_url}/web/pedidos/ultimo-reciente";

                async function verificarNuevosPedidos() {{
                    try {{
                        const res = await fetch(apiUrl);
                        if (!res.ok) return;
                        const data = await res.json();

                        if (!data || typeof data.id === 'undefined') return;

                        if (ultimoIdConocido !== null && data.id > ultimoIdConocido) {{
                            dispararAlertaVenta(data.numero_factura || '0000', data.total || 0.0, data.cliente || 'Cliente');
                        }}
                        ultimoIdConocido = data.id;
                    }} catch (e) {{}}
                }}

                function iniciarParpadeoPestaña(numFactura) {{
                    if (flashTimer) clearInterval(flashTimer);
                    let toggle = false;
                    flashTimer = setInterval(() => {{
                        parentDoc.title = toggle ? "🎉 ¡Nueva Venta #" + numFactura + "!" : originalTitle;
                        toggle = !toggle;
                    }}, 1000);

                    const detenerParpadeo = () => {{
                        if (!parentDoc.hidden) {{
                            clearInterval(flashTimer);
                            parentDoc.title = originalTitle;
                            parentDoc.removeEventListener('visibilitychange', detenerParpadeo);
                            parentDoc.removeEventListener('mousemove', detenerParpadeo);
                        }}
                    }};
                    parentDoc.addEventListener('visibilitychange', detenerParpadeo);
                    parentDoc.addEventListener('mousemove', detenerParpadeo);
                }}

                function dispararAlertaVenta(numFactura, total, cliente) {{
                    const sound = parentDoc.getElementById('sound-cash');
                    if (sound) {{
                        sound.currentTime = 0;
                        sound.play().catch(() => reproducirRespaldoWebAudio());
                    }} else {{
                        reproducirRespaldoWebAudio();
                    }}

                    if (typeof confetti === 'function') {{
                        confetti({{
                            particleCount: 150,
                            spread: 90,
                            origin: {{ y: 0.7 }}
                        }});
                    }}

                    iniciarParpadeoPestaña(numFactura);

                    const card = parentDoc.createElement('div');
                    card.style.position = 'fixed';
                    card.style.bottom = '30px';
                    card.style.right = '30px';
                    card.style.backgroundColor = '#ea580c';
                    card.style.color = '#ffffff';
                    card.style.padding = '18px 25px';
                    card.style.borderRadius = '16px';
                    card.style.boxShadow = '0 15px 30px rgba(0,0,0,0.4)';
                    card.style.fontWeight = 'bold';
                    card.style.fontSize = '15px';
                    card.style.zIndex = '99999999';
                    card.style.fontFamily = 'sans-serif';
                    card.style.border = '2px solid #ffffff';
                    card.innerHTML = "🎉 ¡Nueva Venta en Directo!<br><span style='font-size:13px; font-weight:normal;'>Factura #" + numFactura + " - " + cliente + " ($" + Number(total).toFixed(2) + ")</span>";

                    parentDoc.body.appendChild(card);
                    setTimeout(() => {{ card.remove(); }}, 10000);
                }}

                setInterval(verificarNuevosPedidos, 20000);
                verificarNuevosPedidos();
            }})();
        </script>
    </body>
    </html>
    """
    components.html(widget_html, height=0, width=0)