(function () {
    const rawData = localStorage.getItem('barbero') || sessionStorage.getItem('barbero');
    let barberoData = {};
    try {
        barberoData = rawData ? JSON.parse(rawData) : {};
    } catch (e) {
        barberoData = {};
    }

    window.cerrarSesion = function () {
        localStorage.removeItem('barbero');
        sessionStorage.removeItem('barbero');
        sessionStorage.removeItem('pagina_adelante_dashboard');
        window.location.href = 'barbero.html';
    };

    const style = document.createElement('style');
    style.textContent = `
        header.bst-header {
            display: flex !important;
            align-items: flex-start !important;
            justify-content: space-between !important;
            padding: 20px 30px !important;
            width: 100% !important;
            height: auto !important;
            overflow: visible !important;
            box-sizing: border-box !important;
            position: relative !important;
        }
        header.bst-header::before {
            content: "" !important;
            width: 110px !important;
            flex-shrink: 0 !important;
        }
        header.bst-header .brand-title {
            margin: 0 auto !important;
            text-align: center !important;
        }
        .header-user-actions {
            width: 110px !important;
            flex-shrink: 0 !important;
            display: flex !important;
            flex-direction: column !important;
            align-items: center !important;
            gap: 8px !important;
            z-index: 9999 !important;
        }
        .user-avatar-btn {
            background: none !important;
            border: none !important;
            padding: 0 !important;
            cursor: pointer !important;
            position: static !important;
        }
        .user-avatar {
            width: 45px !important;
            height: 45px !important;
            border-radius: 50% !important;
            object-fit: cover !important;
            border: 2px solid #d4af37 !important;
            box-shadow: 0 4px 10px rgba(0, 0, 0, 0.5) !important;
        }
        .logout-btn {
            display: inline-block !important;
            background: rgba(15, 15, 15, 0.92) !important;
            border: 1px solid #d4af37 !important;
            border-radius: 6px !important;
            color: #d4af37 !important;
            font-family: 'Montserrat', sans-serif !important;
            font-size: 0.72rem !important;
            font-weight: 700 !important;
            padding: 5px 9px !important;
            cursor: pointer !important;
            white-space: nowrap !important;
            box-shadow: 0 3px 8px rgba(0, 0, 0, 0.6) !important;
        }
        .logout-btn:hover {
            background: #d4af37 !important;
            color: #000000 !important;
        }
    `;
    document.head.appendChild(style);

    function montarCabecera() {
        const header = document.querySelector('header');
        if (!header) return;

        header.classList.add('bst-header');

        // Eliminar el botón suelto antiguo si existía
        const oldBtn = header.querySelector('.user-avatar-btn');
        if (oldBtn && !oldBtn.closest('.header-user-actions')) {
            oldBtn.remove();
        }

        if (!header.querySelector('.header-user-actions')) {
            const fotoUrl = barberoData.foto_perfil || 'https://via.placeholder.com/50';
            const userBox = document.createElement('div');
            userBox.className = 'header-user-actions';
            userBox.innerHTML = `
                <button class="user-avatar-btn" onclick="window.location.href='configuracion_barbero.html'" title="Ir a Configuración y Perfil">
                    <img id="avatar-img" src="${fotoUrl}" alt="Perfil Barbero" class="user-avatar">
                </button>
                <button class="logout-btn" onclick="cerrarSesion()" title="Cerrar sesión">Cerrar sesión</button>
            `;
            header.appendChild(userBox);
        }
    }

    if (document.readyState === 'loading') {
        document.addEventListener('DOMContentLoaded', montarCabecera);
    } else {
        montarCabecera();
    }
})();