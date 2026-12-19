window.flowFormatNote = (editorId, format) => {
    const element = document.getElementById(editorId);
    const editor = element instanceof HTMLTextAreaElement ? element : element?.querySelector('textarea');
    if (!editor) return;

    const {value, selectionStart: start, selectionEnd: end} = editor;
    const selected = value.slice(start, end);
    let rangeStart = start;
    let rangeEnd = end;
    let replacement;
    let selectionOffset;
    let selectionLength;

    if (format === 'bold' || format === 'italic') {
        const marker = format === 'bold' ? '**' : '_';
        if (selected && start >= marker.length &&
            value.slice(start - marker.length, start) === marker && value.startsWith(marker, end)) {
            rangeStart -= marker.length;
            rangeEnd += marker.length;
            replacement = selected;
            selectionOffset = 0;
            selectionLength = selected.length;
        } else {
            const text = selected || 'Texto';
            replacement = marker + text + marker;
            selectionOffset = marker.length;
            selectionLength = text.length;
        }
    } else {
        // Work on whole lines, without taking the next line when the selection ends at its start.
        rangeStart = start === 0 ? 0 : value.lastIndexOf('\n', start - 1) + 1;
        const lastCharacter = end > start && value[end - 1] === '\n' ? end - 1 : end;
        const nextBreak = value.indexOf('\n', lastCharacter);
        rangeEnd = nextBreak === -1 ? value.length : nextBreak;
        const text = value.slice(rangeStart, rangeEnd);

        if (format === 'code') {
            const longestFence = Math.max(2, ...(text.match(/`+/g) || []).map(run => run.length));
            const fence = '`'.repeat(longestFence + 1);
            const lines = text || 'código';
            replacement = `${fence}\n${lines}\n${fence}`;
            selectionOffset = fence.length + 1;
            selectionLength = lines.length;
        } else {
            const styles = {
                heading: {pattern: /^#{1,6}\s+/, prefix: () => '## '},
                bullet: {pattern: /^[-+*]\s+/, prefix: () => '- '},
                numbered: {pattern: /^\d+\.\s+/, prefix: index => `${index + 1}. `},
                quote: {pattern: /^>\s?/, prefix: () => '> '},
            };
            const style = styles[format];
            if (!style) return;
            const lines = text.split('\n');
            const hasText = lines.some(line => line.trim());
            const removeStyle = hasText && lines.every(line => !line.trim() || style.pattern.test(line));
            let index = 0;
            replacement = lines.map(line => {
                if (!line.trim() && lines.length > 1) return line;
                const unformatted = line.replace(style.pattern, '');
                return removeStyle ? unformatted : style.prefix(index++) + unformatted;
            }).join('\n');
            selectionOffset = hasText ? 0 : replacement.length;
            selectionLength = hasText ? replacement.length : 0;
        }
    }

    editor.focus();
    editor.setSelectionRange(rangeStart, rangeEnd);
    if (!document.execCommand('insertText', false, replacement)) {
        editor.setRangeText(replacement, rangeStart, rangeEnd, 'end');
        editor.dispatchEvent(new Event('input', {bubbles: true}));
    }
    const selectionStart = rangeStart + selectionOffset;
    editor.setSelectionRange(selectionStart, selectionStart + selectionLength);
};

window.flowNoteUploads = new Set();

window.flowMarkImageDestination = (editorId, emit) => {
    const element = document.getElementById(editorId);
    const editor = element instanceof HTMLTextAreaElement ? element : element?.querySelector('textarea');
    if (!editor) return;
    const {value, selectionStart} = editor;
    const lineStart = value.slice(0, selectionStart).lastIndexOf('\n') + 1;
    emit({content: value, offset: Array.from(value.slice(0, lineStart)).length});
};

window.flowManipulateNoteImage = (event, emit) => {
    if (event.button !== 0) return;
    const preview = event.currentTarget;
    const handle = event.target.closest('[data-corner]');
    let frame = preview.querySelector('.flow-image-selection');
    const image = handle ? frame?.selectedImage : event.target.closest('img[data-note-image]');
    if (!image) {
        frame?.remove();
        return;
    }
    event.preventDefault();
    if (!handle) {
        image.focus({preventScroll: true});
        frame?.remove();
        frame = document.createElement('div');
        frame.className = 'flow-image-selection';
        frame.selectedImage = image;
        for (const corner of ['nw', 'ne', 'sw', 'se']) {
            const grip = document.createElement('span');
            grip.dataset.corner = corner;
            frame.append(grip);
        }
        preview.append(frame);
    }

    const positionFrame = () => {
        const rect = image.getBoundingClientRect();
        const area = preview.getBoundingClientRect();
        frame.style.left = `${rect.left - area.left + preview.scrollLeft}px`;
        frame.style.top = `${rect.top - area.top + preview.scrollTop}px`;
        frame.style.width = `${rect.width}px`;
        frame.style.height = `${rect.height}px`;
    };
    positionFrame();

    const start = image.getBoundingClientRect();
    const parent = image.closest('p, li, blockquote, td') || preview;
    const parentWidth = parent.clientWidth || preview.clientWidth;
    const initialWidth = image.style.width;
    const version = preview.dataset.noteVersion;
    const offset = Number(image.dataset.noteImage);
    const source = image.getAttribute('src');
    let moved = false;
    let width;
    let drop;
    let alignment;
    const listeners = new AbortController();
    const options = {signal: listeners.signal};

    const move = pointer => {
        if (pointer.pointerId !== event.pointerId) return;
        const dx = pointer.clientX - event.clientX;
        const dy = pointer.clientY - event.clientY;
        if (!moved && Math.hypot(dx, dy) < 5) return;
        moved = true;
        if (handle) {
            const horizontal = handle.dataset.corner.endsWith('e') ? dx : -dx;
            const vertical = (handle.dataset.corner.startsWith('s') ? dy : -dy) * start.width / Math.max(start.height, 1);
            const delta = Math.abs(horizontal) > Math.abs(vertical) ? horizontal : vertical;
            width = Math.min(100, Math.max(10, Math.round((start.width + delta) * 100 / parentWidth)));
            image.style.width = `${width}%`;
        } else {
            const area = preview.getBoundingClientRect();
            const within = pointer.clientX >= area.left && pointer.clientX <= area.right
                && pointer.clientY >= area.top && pointer.clientY <= area.bottom;
            drop?.classList.remove('is-target');
            drop = undefined;
            preview.classList.add('flow-image-dragging');
            if (within) {
                const zones = [...preview.querySelectorAll('[data-note-drop]')];
                const distance = zone => Math.abs(zone.getBoundingClientRect().top - pointer.clientY);
                drop = zones.reduce((closest, zone) => !closest || distance(zone) < distance(closest) ? zone : closest, null);
                drop?.classList.add('is-target');
                const fraction = (pointer.clientX - area.left) / area.width;
                alignment = fraction < 1 / 3 ? 'left' : fraction < 2 / 3 ? 'center' : 'right';
            }
            image.style.transform = `translate(${dx}px, ${dy}px)`;
        }
        positionFrame();
    };

    const finish = pointer => {
        if (pointer?.pointerId !== undefined && pointer.pointerId !== event.pointerId) return;
        listeners.abort();
        preview.classList.remove('flow-image-dragging');
        drop?.classList.remove('is-target');
        image.style.transform = '';
        const committed = pointer?.type === 'pointerup' && moved && image.isConnected;
        if (committed && handle) {
            emit({version, offset, source, width});
        } else if (committed && drop) {
            emit({version, offset, source, line: Number(drop.dataset.noteDrop), alignment});
        } else {
            image.style.width = initialWidth;
        }
        if (image.isConnected) positionFrame();
    };

    window.addEventListener('pointermove', move, options);
    window.addEventListener('pointerup', finish, options);
    window.addEventListener('pointercancel', finish, options);
    window.addEventListener('blur', finish, options);
};

window.flowPasteNoteImages = async (event, editorId, statusId, draftToken) => {
    const images = Array.from(event.clipboardData?.files || []).filter(file => file.type.startsWith('image/'));
    if (!images.length) return;
    event.preventDefault();
    const editor = document.getElementById(editorId);
    const status = document.getElementById(statusId);
    if (!editor || !status || window.flowNoteUploads.has(editorId)) return;

    window.flowNoteUploads.add(editorId);
    status.textContent = 'Pegando imagen…';
    const inserted = [];
    let failure = '';
    try {
        for (const image of images) {
            const response = await fetch(`/notas/borradores/${draftToken}/imagenes`, {
                method: 'POST',
                body: image,
            });
            const result = await response.json();
            if (!response.ok) throw new Error(result.detail || 'No se pudo pegar la imagen.');
            inserted.push(`![Imagen pegada](${result.src})`);
        }
    } catch (error) {
        failure = error.message || 'No se pudo pegar la imagen.';
    } finally {
        window.flowNoteUploads.delete(editorId);
    }

    if (inserted.length) {
        const {value, selectionStart, selectionEnd} = editor;
        const start = value.slice(0, selectionStart);
        const end = value.slice(selectionEnd);
        const before = !start || start.endsWith('\n\n') ? '' : start.endsWith('\n') ? '\n' : '\n\n';
        const after = end.startsWith('\n\n') ? '' : end.startsWith('\n') ? '\n' : '\n\n';
        const markup = before + inserted.join('\n\n') + after;
        editor.setSelectionRange(selectionStart, selectionEnd);
        if (editor.isConnected) editor.focus();
        if (!editor.isConnected || !document.execCommand('insertText', false, markup)) {
            editor.setRangeText(markup, selectionStart, selectionEnd, 'end');
            editor.dispatchEvent(new Event('input', {bubbles: true}));
        }
    }
    status.textContent = failure || 'Imagen pegada. Ábrela en Edición visual para ajustarla.';
};
