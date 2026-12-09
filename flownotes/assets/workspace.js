try {
    if (localStorage.getItem('flownotes-sidebar') === 'compact') {
        document.documentElement.dataset.sidebar = 'compact';
    }
} catch {
    // The workspace is still usable when the browser blocks storage.
}

window.flowToggleSidebar = (button) => {
    const state = document.documentElement.dataset;
    if (matchMedia('(max-width: 760px)').matches) {
        const opening = state.sidebarOpen !== 'yes';
        state.sidebarOpen = opening ? 'yes' : 'no';
        button?.setAttribute('aria-expanded', String(opening));
        if (opening) document.querySelector('#flow-sidebar a')?.focus();
        return;
    }
    state.sidebar = state.sidebar === 'compact' ? 'expanded' : 'compact';
    button?.setAttribute('aria-expanded', String(state.sidebar !== 'compact'));
    try {
        localStorage.setItem('flownotes-sidebar', state.sidebar);
    } catch {
        // Leave the current layout active even if it cannot be saved.
    }
};

window.flowCloseMobileSidebar = () => {
    delete document.documentElement.dataset.sidebarOpen;
    const toggle = document.querySelector('.flow-toggle-mobile');
    toggle?.setAttribute('aria-expanded', 'false');
    toggle?.focus();
};

document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && document.documentElement.dataset.sidebarOpen === 'yes') {
        window.flowCloseMobileSidebar();
    }
});
