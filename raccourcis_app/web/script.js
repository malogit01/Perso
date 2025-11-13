console.log('script.js chargé, début exécution');
// Placeholder (1x1 transparent gif) used when an icon is missing or invalid
const DEFAULT_ICON_JS = 'data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw==';
// DOM Elements
const toggleFormBtn = document.getElementById('toggleFormBtn');
const gridViewBtn = document.getElementById('gridViewBtn');
const listViewBtn = document.getElementById('listViewBtn');
const shortcutForm = document.getElementById('shortcutForm');
const addShortcutForm = document.getElementById('addShortcutForm');
const shortcutsContainer = document.getElementById('shortcutsContainer');
const previewIcon = document.getElementById('previewIcon');
const previewName = document.getElementById('previewName');
const cancelFormBtn = document.getElementById('cancelForm');

// Toggle form visibility
toggleFormBtn.addEventListener('click', () => {
    shortcutForm.classList.toggle('hidden');
});

cancelFormBtn.addEventListener('click', () => {
    shortcutForm.classList.add('hidden');
    addShortcutForm.reset();
    previewIcon.src = '';
    previewName.textContent = '';
});

// View mode toggle
const toggleViewBtn = document.getElementById('toggleViewBtn');
let isGridView = true;

toggleViewBtn.addEventListener('click', () => {
    isGridView = !isGridView;
    toggleViewBtn.textContent = isGridView ? 'Mode Liste' : 'Mode Grille';
    shortcutsContainer.className = isGridView ? 'grid-view' : 'list-view';
});

// File browsing
document.getElementById('browseFile').addEventListener('click', async () => {
    const result = await window.pywebview.api.pickFile();
    if (result) {
        document.getElementById('path').value = result.path;
        if (!document.getElementById('iconPath').value) {
            previewIcon.src = result.icon;
        }
        updatePreview();
    }
});

document.getElementById('browseIcon').addEventListener('click', async () => {
    try {
        const iconData = await window.pywebview.api.pickIcon();
        if (iconData) {
            document.getElementById('iconPath').value = '(Icône personnalisée)';
            previewIcon.src = iconData;
            updatePreview();
        }
    } catch (error) {
        console.error('Erreur lors de la sélection de l\'icône:', error);
    }
});

// Preview updates
document.getElementById('name').addEventListener('input', updatePreview);

function updatePreview() {
    const nameInput = document.getElementById('name');
    previewName.textContent = nameInput.value || 'Aperçu';
}

// Form submission
addShortcutForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const data = {
        name: document.getElementById('name').value,
        path: document.getElementById('path').value,
        icon: previewIcon.src || "(Icône par défaut)",
        description: document.getElementById('description').value
    };
    
    const editIndex = addShortcutForm.dataset.editIndex;
    if (editIndex !== undefined) {
        // Mode édition
        await window.pywebview.api.updateShortcut(parseInt(editIndex), data);
        delete addShortcutForm.dataset.editIndex;
        const submitBtn = addShortcutForm.querySelector('button[type="submit"]');
        submitBtn.textContent = 'Ajouter';
    } else {
        // Mode ajout
        await window.pywebview.api.addShortcut(data);
    }
    
    await renderShortcuts();
    
    // Reset form and hide
    addShortcutForm.reset();
    previewIcon.src = '';
    previewName.textContent = '';
    shortcutForm.classList.add('hidden');
});

// Gestion du menu contextuel
function showContextMenu(e, shortcutEl, shortcut, index) {
    e.preventDefault();
    // Supprimer tout menu contextuel existant
    const oldMenu = document.querySelector('.context-menu');
    if (oldMenu) oldMenu.remove();

    // Créer le nouveau menu
    const menu = document.createElement('div');
    menu.className = 'context-menu';
    menu.innerHTML = `
        <div class="menu-item edit">Modifier</div>
        <div class="menu-item delete">Supprimer</div>
    `;
    
    // Positionner le menu
    menu.style.left = `${e.pageX}px`;
    menu.style.top = `${e.pageY}px`;
    document.body.appendChild(menu);

    // Gestionnaires d'événements
    menu.querySelector('.edit').onclick = () => {
        openEditForm(shortcut, index);
        menu.remove();
    };

    menu.querySelector('.delete').onclick = async () => {
        if (confirm('Voulez-vous vraiment supprimer ce raccourci ?')) {
            await window.pywebview.api.deleteShortcut(index);
            await renderShortcuts();
        }
        menu.remove();
    };

    // Fermer le menu au clic ailleurs
    document.addEventListener('click', function closeMenu(e) {
        if (!menu.contains(e.target)) {
            menu.remove();
            document.removeEventListener('click', closeMenu);
        }
    });
}

// Formulaire d'édition
function openEditForm(shortcut, index) {
    shortcutForm.classList.remove('hidden');
    document.getElementById('name').value = shortcut.name;
    document.getElementById('path').value = shortcut.path;
    document.getElementById('description').value = shortcut.description || '';
    previewIcon.src = shortcut.icon;
    previewName.textContent = shortcut.name;
    
    // Modifier le formulaire pour le mode édition
    const submitBtn = addShortcutForm.querySelector('button[type="submit"]');
    submitBtn.textContent = 'Modifier';
    addShortcutForm.dataset.editIndex = index;
}

// Shortcuts rendering
async function renderShortcuts() {
    try {
        const shortcuts = await window.pywebview.api.getShortcuts();
        shortcutsContainer.innerHTML = '';
        if (!shortcuts || !Array.isArray(shortcuts) || shortcuts.length === 0) {
            shortcutsContainer.innerHTML = '<div style="color:#888;text-align:center;margin-top:2em">Aucun raccourci à afficher</div>';
            return;
        }
        shortcuts.forEach((shortcut, index) => {
            const shortcutEl = document.createElement('div');
            shortcutEl.className = 'shortcut';
            shortcutEl.onclick = (e) => {
                if (e.button === 0) { // Clic gauche
                    window.pywebview.api.openShortcut(shortcut.path);
                }
            };
            shortcutEl.oncontextmenu = (e) => showContextMenu(e, shortcutEl, shortcut, index);
            
            const img = document.createElement('img');
            img.alt = shortcut.name;
            // Use the provided icon or the default placeholder
            img.src = shortcut.icon || DEFAULT_ICON_JS;
            // If image fails to load (invalid URL, server root, etc.) use placeholder and mark
            img.onerror = () => {
                img.src = DEFAULT_ICON_JS;
                img.classList.add('missing');
            };
            const info = document.createElement('div');
            info.className = 'shortcut-info';
            const name = document.createElement('div');
            name.className = 'shortcut-name';
            name.textContent = shortcut.name;
            if (shortcut.description) {
                const desc = document.createElement('div');
                desc.className = 'shortcut-description';
                desc.textContent = shortcut.description;
                info.appendChild(name);
                info.appendChild(desc);
            } else {
                info.appendChild(name);
            }
            shortcutEl.appendChild(img);
            shortcutEl.appendChild(info);
            shortcutsContainer.appendChild(shortcutEl);
        });
    } catch (e) {
        shortcutsContainer.innerHTML = '<div style="color:red;text-align:center;margin-top:2em">Erreur lors du chargement des raccourcis</div>';
        console.error('Erreur lors du chargement des raccourcis:', e);
    }
}

// Theme management
const stylePanel = document.getElementById('stylePanel');
const toggleStyleBtn = document.getElementById('toggleStyleBtn');
const presetTheme = document.getElementById('presetTheme');
const primaryColor = document.getElementById('primaryColor');
const accentColor = document.getElementById('accentColor');
const backgroundColor = document.getElementById('backgroundColor');
const borderRadius = document.getElementById('borderRadius');
const shadowSize = document.getElementById('shadowSize');
const saveThemeBtn = document.getElementById('saveTheme');
const themeNameInput = document.getElementById('themeName');
const savedThemesContainer = document.getElementById('savedThemes');

// Predefined themes
const presetThemes = {
    default: {
        primaryColor: '#2c3e50',
        accentColor: '#3498db',
        backgroundColor: '#f5f6fa',
        borderRadius: 4,
        shadowSize: 4
    },
    modern: {
        primaryColor: '#1a237e',
        accentColor: '#00bcd4',
        backgroundColor: '#fafafa',
        borderRadius: 8,
        shadowSize: 8
    },
    soft: {
        primaryColor: '#5d4037',
        accentColor: '#8d6e63',
        backgroundColor: '#efebe9',
        borderRadius: 16,
        shadowSize: 12
    },
    sharp: {
        primaryColor: '#212121',
        accentColor: '#f44336',
        backgroundColor: '#ffffff',
        borderRadius: 0,
        shadowSize: 2
    },
    dark: {
        primaryColor: '#263238',
        accentColor: '#4caf50',
        backgroundColor: '#37474f',
        borderRadius: 6,
        shadowSize: 10
    }
};

// Toggle style panel
toggleStyleBtn.addEventListener('click', () => {
    stylePanel.classList.toggle('hidden');
});

document.getElementById('closeStyle').addEventListener('click', () => {
    stylePanel.classList.add('hidden');
});

// Apply theme from inputs
document.getElementById('applyStyle').addEventListener('click', async () => {
    const theme = {
        primaryColor: primaryColor.value,
        accentColor: accentColor.value,
        backgroundColor: backgroundColor.value,
        borderRadius: parseInt(borderRadius.value),
        shadowSize: parseInt(shadowSize.value)
    };
    applyTheme(theme);
    await window.pywebview.api.saveTheme(theme);
});

// Load preset theme
presetTheme.addEventListener('change', () => {
    const theme = presetThemes[presetTheme.value];
    if (theme) {
        primaryColor.value = theme.primaryColor;
        accentColor.value = theme.accentColor;
        backgroundColor.value = theme.backgroundColor;
        borderRadius.value = theme.borderRadius;
        shadowSize.value = theme.shadowSize;
    }
});

// Save custom theme
saveThemeBtn.addEventListener('click', async () => {
    const name = themeNameInput.value.trim();
    if (!name) return;
    
    const theme = {
        name,
        primaryColor: primaryColor.value,
        accentColor: accentColor.value,
        backgroundColor: backgroundColor.value,
        borderRadius: parseInt(borderRadius.value),
        shadowSize: parseInt(shadowSize.value)
    };
    
    await window.pywebview.api.saveCustomTheme(theme);
    themeNameInput.value = '';
    await loadSavedThemes();
});

// Apply theme function
function applyTheme(theme) {
    document.documentElement.style.setProperty('--primary-color', theme.primaryColor);
    document.documentElement.style.setProperty('--accent-color', theme.accentColor);
    document.documentElement.style.setProperty('--border-radius', `${theme.borderRadius}px`);
    document.body.style.backgroundColor = theme.backgroundColor;
    
    const shadowValue = `0 ${theme.shadowSize/2}px ${theme.shadowSize}px rgba(0,0,0,0.1)`;
    document.documentElement.style.setProperty('--shadow', shadowValue);
}

// Load saved themes
async function loadSavedThemes() {
    const themes = await window.pywebview.api.getCustomThemes();
    savedThemesContainer.innerHTML = '';
    
    themes.forEach(theme => {
        const themeEl = document.createElement('div');
        themeEl.className = 'theme-item';
        themeEl.innerHTML = `
            <span>${theme.name}</span>
            <button class="btn small" onclick="applyCustomTheme('${theme.name}')">Appliquer</button>
        `;
        savedThemesContainer.appendChild(themeEl);
    });
}

// Apply a saved custom theme by name
async function applyCustomTheme(name) {
    try {
        const themes = await window.pywebview.api.getCustomThemes();
        const theme = themes.find(t => t.name === name);
        if (!theme) return;
        applyTheme(theme);
        // Update the inputs so the user sees current values
        setThemeInputs(theme);
        // Persist as current theme
        await window.pywebview.api.saveTheme(theme);
    } catch (e) {
        console.error('Erreur en appliquant le thème personnalisé:', e);
    }
}

function setThemeInputs(theme) {
    try {
        primaryColor.value = theme.primaryColor || primaryColor.value;
        accentColor.value = theme.accentColor || accentColor.value;
        backgroundColor.value = theme.backgroundColor || backgroundColor.value;
        borderRadius.value = (typeof theme.borderRadius !== 'undefined') ? theme.borderRadius : borderRadius.value;
        shadowSize.value = (typeof theme.shadowSize !== 'undefined') ? theme.shadowSize : shadowSize.value;
    } catch (e) {
        console.error('Erreur en mettant à jour les contrôles de thème:', e);
    }
}

// Initial load
async function initializeApp() {
    try {
        console.log('Initialisation...');
        await renderShortcuts();
        const savedTheme = await window.pywebview.api.getTheme();
        if (savedTheme) {
            applyTheme(savedTheme);
        }
        await loadSavedThemes();
        console.log('Initialisation terminée');
    } catch (error) {
        console.error('Erreur lors de l\'initialisation:', error);
    }
}

// Attendre que pywebview soit prêt
window.addEventListener('pywebviewready', async () => {
    console.log('pywebview est prêt');
    await initializeApp();
});

// Fallback pour le cas où l'événement ne se déclenche pas
window.addEventListener('load', async () => {
    console.log('Page chargée');
    if (window.pywebview && window.pywebview.api) {
        console.log('pywebview déjà disponible');
        await initializeApp();
    } else {
        console.log('En attente de pywebview...');
    }
});
