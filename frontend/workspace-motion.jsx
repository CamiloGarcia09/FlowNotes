import { createRoot } from 'react-dom/client';
import { AnimatedGroup } from './vendor/motion-primitives/animated-group';
import CountUp from './vendor/react-bits/CountUp';
import { BorderBeam } from './vendor/magicui/border-beam';

const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');

class WorkspaceMotion extends HTMLElement {
    connectedCallback() {
        reducedMotion.addEventListener('change', this.render);
        queueMicrotask(() => {
            if (this.isConnected) this.render();
        });
    }

    disconnectedCallback() {
        reducedMotion.removeEventListener('change', this.render);
        this.clear();
    }

    clear() {
        this.root?.unmount();
        this.mount?.remove();
        this.root = undefined;
        this.mount = undefined;
    }

    render = () => {
        this.clear();
        if (reducedMotion.matches) return;
        const content = this.getAttribute('effect') === 'beam' ? (
            <BorderBeam
                size={100}
                duration={1.6}
                colorFrom="var(--flow-accent)"
                colorTo="#528fb9"
                transition={{ repeat: 0 }}
            />
        ) : this.overview();
        if (!content) return;
        this.mount = document.createElement('div');
        this.mount.className = 'flow-motion-mount';
        this.mount.setAttribute('aria-hidden', 'true');
        this.append(this.mount);
        this.root = createRoot(this.mount);
        this.root.render(content);
    };

    overview() {
        const metrics = Array.from(this.querySelectorAll('[data-value]'));
        if (!metrics.length) return null;
        return (
            <AnimatedGroup className="flow-overview-grid flow-overview-animated" preset="slide">
                {metrics.map(metric => (
                    <div className="flow-overview-tile" data-tone={metric.dataset.tone} key={metric.dataset.label}>
                        <CountUp to={Number(metric.dataset.value)} duration={0.65} trigger="load" />
                        <span>{metric.dataset.label}</span>
                    </div>
                ))}
            </AnimatedGroup>
        );
    }
}

customElements.define('flownotes-motion', WorkspaceMotion);
