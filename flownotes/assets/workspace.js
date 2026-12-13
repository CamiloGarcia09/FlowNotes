window.flowToggleSidebar = (button) => {
    const state = document.documentElement.dataset;
    const opening = state.sidebarOpen !== 'yes';
    state.sidebarOpen = opening ? 'yes' : 'no';
    button.setAttribute('aria-expanded', String(opening));
    if (opening) document.querySelector('#flow-sidebar a')?.focus();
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
