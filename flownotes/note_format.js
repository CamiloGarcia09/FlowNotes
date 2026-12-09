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
    status.textContent = failure || 'Imagen pegada. Puedes verla en Vista previa.';
};
