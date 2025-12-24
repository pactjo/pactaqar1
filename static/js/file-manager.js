class FileManager {
    constructor(options = {}) {
        this.uploadUrl = options.uploadUrl || '/api/file-attachments/upload';
        this.listUrl = options.listUrl || '/api/file-attachments';
        this.deleteUrl = options.deleteUrl || '/api/file-attachments';
        this.entityType = options.entityType || null;
        this.entityId = options.entityId || null;
        this.attachmentType = options.attachmentType || 'general';
        this.onUploadComplete = options.onUploadComplete || function() {};
        this.onDelete = options.onDelete || function() {};
        this.maxFileSize = options.maxFileSize || 10 * 1024 * 1024;
        this.allowedTypes = options.allowedTypes || null;
    }

    init(dropZoneId, fileListId) {
        this.dropZone = document.getElementById(dropZoneId);
        this.fileList = document.getElementById(fileListId);
        
        if (this.dropZone) {
            this.setupDropZone();
        }
        
        if (this.fileList) {
            this.loadFiles();
        }
    }

    setupDropZone() {
        const input = this.dropZone.querySelector('input[type="file"]');
        
        ['dragenter', 'dragover', 'dragleave', 'drop'].forEach(eventName => {
            this.dropZone.addEventListener(eventName, (e) => {
                e.preventDefault();
                e.stopPropagation();
            });
        });

        ['dragenter', 'dragover'].forEach(eventName => {
            this.dropZone.addEventListener(eventName, () => {
                this.dropZone.classList.add('dragover');
            });
        });

        ['dragleave', 'drop'].forEach(eventName => {
            this.dropZone.addEventListener(eventName, () => {
                this.dropZone.classList.remove('dragover');
            });
        });

        this.dropZone.addEventListener('drop', (e) => {
            const files = e.dataTransfer.files;
            this.handleFiles(files);
        });

        if (input) {
            input.addEventListener('change', (e) => {
                this.handleFiles(e.target.files);
            });
        }

        this.dropZone.addEventListener('click', () => {
            if (input) input.click();
        });
    }

    handleFiles(files) {
        [...files].forEach(file => {
            if (this.validateFile(file)) {
                this.uploadFile(file);
            }
        });
    }

    validateFile(file) {
        if (file.size > this.maxFileSize) {
            this.showError(`File "${file.name}" is too large. Maximum size is ${this.formatFileSize(this.maxFileSize)}.`);
            return false;
        }

        if (this.allowedTypes && !this.allowedTypes.includes(file.type)) {
            this.showError(`File type "${file.type}" is not allowed.`);
            return false;
        }

        return true;
    }

    async uploadFile(file) {
        const formData = new FormData();
        formData.append('file', file);
        formData.append('attachment_type', this.attachmentType);
        
        if (this.entityType) {
            formData.append('entity_type', this.entityType);
        }
        if (this.entityId) {
            formData.append('entity_id', this.entityId);
        }

        const progressItem = this.createProgressItem(file.name);

        try {
            const response = await fetch(this.uploadUrl, {
                method: 'POST',
                body: formData
            });

            const data = await response.json();

            if (data.success) {
                this.removeProgressItem(progressItem);
                this.addFileToList(data.attachment);
                this.onUploadComplete(data.attachment);
                this.showSuccess(`"${file.name}" uploaded successfully.`);
            } else {
                this.removeProgressItem(progressItem);
                this.showError(data.error || 'Upload failed');
            }
        } catch (error) {
            this.removeProgressItem(progressItem);
            this.showError('Upload failed: ' + error.message);
        }
    }

    createProgressItem(filename) {
        if (!this.fileList) return null;

        const item = document.createElement('div');
        item.className = 'file-preview-item uploading';
        item.innerHTML = `
            <div class="file-icon">
                <i class="bi bi-cloud-upload text-primary"></i>
            </div>
            <div class="file-name">${filename}</div>
            <div class="progress mt-2" style="height: 4px;">
                <div class="progress-bar progress-bar-striped progress-bar-animated" style="width: 100%"></div>
            </div>
        `;
        this.fileList.prepend(item);
        return item;
    }

    removeProgressItem(item) {
        if (item) {
            item.remove();
        }
    }

    addFileToList(attachment) {
        if (!this.fileList) return;

        const icon = this.getFileIcon(attachment.filename);
        const item = document.createElement('div');
        item.className = 'file-preview-item';
        item.dataset.id = attachment.id;
        item.innerHTML = `
            <div class="file-actions">
                <button type="button" class="btn btn-sm btn-outline-danger delete-btn" title="Delete">
                    <i class="bi bi-trash"></i>
                </button>
            </div>
            ${this.isImageFile(attachment.filename) ? 
                `<img src="${attachment.url}" alt="${attachment.filename}">` :
                `<div class="file-icon">${icon}</div>`
            }
            <div class="file-name" title="${attachment.filename}">${attachment.filename}</div>
            <div class="text-center">
                <a href="${attachment.url}" target="_blank" class="btn btn-sm btn-outline-primary">
                    <i class="bi bi-download"></i>
                </a>
            </div>
        `;

        const deleteBtn = item.querySelector('.delete-btn');
        deleteBtn.addEventListener('click', (e) => {
            e.stopPropagation();
            this.confirmDelete(attachment.id, item);
        });

        this.fileList.prepend(item);
    }

    async loadFiles() {
        if (!this.fileList) return;

        let url = this.listUrl;
        const params = new URLSearchParams();
        
        if (this.entityType) params.append('entity_type', this.entityType);
        if (this.entityId) params.append('entity_id', this.entityId);
        if (this.attachmentType) params.append('attachment_type', this.attachmentType);
        
        if (params.toString()) {
            url += '?' + params.toString();
        }

        try {
            const response = await fetch(url);
            const files = await response.json();
            
            this.fileList.innerHTML = '';
            files.forEach(file => {
                this.addFileToList({
                    id: file.id,
                    filename: file.filename,
                    url: file.url,
                    size: file.size
                });
            });
        } catch (error) {
            console.error('Failed to load files:', error);
        }
    }

    confirmDelete(attachmentId, item) {
        if (confirm('Are you sure you want to delete this file?')) {
            this.deleteFile(attachmentId, item);
        }
    }

    async deleteFile(attachmentId, item) {
        try {
            const response = await fetch(`${this.deleteUrl}/${attachmentId}`, {
                method: 'DELETE'
            });

            const data = await response.json();

            if (data.success) {
                item.remove();
                this.onDelete(attachmentId);
                this.showSuccess('File deleted successfully.');
            } else {
                this.showError(data.error || 'Delete failed');
            }
        } catch (error) {
            this.showError('Delete failed: ' + error.message);
        }
    }

    getFileIcon(filename) {
        const ext = filename.split('.').pop().toLowerCase();
        const iconMap = {
            'pdf': '<i class="bi bi-file-pdf text-danger"></i>',
            'doc': '<i class="bi bi-file-word text-primary"></i>',
            'docx': '<i class="bi bi-file-word text-primary"></i>',
            'xls': '<i class="bi bi-file-excel text-success"></i>',
            'xlsx': '<i class="bi bi-file-excel text-success"></i>',
            'ppt': '<i class="bi bi-file-ppt text-warning"></i>',
            'pptx': '<i class="bi bi-file-ppt text-warning"></i>',
            'zip': '<i class="bi bi-file-zip text-secondary"></i>',
            'rar': '<i class="bi bi-file-zip text-secondary"></i>',
            'txt': '<i class="bi bi-file-text text-muted"></i>',
            'csv': '<i class="bi bi-file-spreadsheet text-success"></i>',
            'jpg': '<i class="bi bi-file-image text-info"></i>',
            'jpeg': '<i class="bi bi-file-image text-info"></i>',
            'png': '<i class="bi bi-file-image text-info"></i>',
            'gif': '<i class="bi bi-file-image text-info"></i>',
            'webp': '<i class="bi bi-file-image text-info"></i>'
        };
        return iconMap[ext] || '<i class="bi bi-file-earmark text-secondary"></i>';
    }

    isImageFile(filename) {
        const ext = filename.split('.').pop().toLowerCase();
        return ['jpg', 'jpeg', 'png', 'gif', 'webp'].includes(ext);
    }

    formatFileSize(bytes) {
        if (bytes < 1024) return bytes + ' B';
        if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
        return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
    }

    showError(message) {
        this.showToast(message, 'danger');
    }

    showSuccess(message) {
        this.showToast(message, 'success');
    }

    showToast(message, type = 'info') {
        const toast = document.createElement('div');
        toast.className = `alert alert-${type} position-fixed top-0 end-0 m-3`;
        toast.style.zIndex = '9999';
        toast.innerHTML = message;
        document.body.appendChild(toast);
        
        setTimeout(() => {
            toast.remove();
        }, 3000);
    }
}

class EnhancedFileUploader {
    constructor(containerId, options = {}) {
        this.container = document.getElementById(containerId);
        if (!this.container) return;
        
        this.uploadUrl = options.uploadUrl || '';
        this.maxFileSize = options.maxFileSize || 10 * 1024 * 1024;
        this.acceptedTypes = options.acceptedTypes || '.pdf,.doc,.docx,.png,.jpg,.jpeg,.txt,.xlsx,.xls';
        this.multiple = options.multiple !== false;
        this.onUpload = options.onUpload || function() {};
        this.onRemove = options.onRemove || function() {};
        this.previewFiles = [];
        
        this.render();
        this.bindEvents();
    }
    
    render() {
        this.container.innerHTML = `
            <div class="enhanced-upload-wrapper">
                <div class="enhanced-dropzone" id="${this.container.id}-dropzone">
                    <input type="file" class="enhanced-file-input" id="${this.container.id}-input" 
                           ${this.multiple ? 'multiple' : ''} accept="${this.acceptedTypes}">
                    <div class="dropzone-content">
                        <i class="bi bi-cloud-arrow-up"></i>
                        <h5>Drag & Drop Files Here</h5>
                        <p class="text-muted mb-2">or click to browse</p>
                        <span class="badge bg-light text-dark">Max ${this.formatSize(this.maxFileSize)} per file</span>
                    </div>
                </div>
                <div class="enhanced-file-list" id="${this.container.id}-list"></div>
            </div>
        `;
        
        this.dropzone = this.container.querySelector('.enhanced-dropzone');
        this.fileInput = this.container.querySelector('.enhanced-file-input');
        this.fileList = this.container.querySelector('.enhanced-file-list');
    }
    
    bindEvents() {
        ['dragenter', 'dragover', 'dragleave', 'drop'].forEach(event => {
            this.dropzone.addEventListener(event, e => {
                e.preventDefault();
                e.stopPropagation();
            });
        });
        
        ['dragenter', 'dragover'].forEach(event => {
            this.dropzone.addEventListener(event, () => {
                this.dropzone.classList.add('dragging');
            });
        });
        
        ['dragleave', 'drop'].forEach(event => {
            this.dropzone.addEventListener(event, () => {
                this.dropzone.classList.remove('dragging');
            });
        });
        
        this.dropzone.addEventListener('drop', e => {
            const files = e.dataTransfer.files;
            this.handleFiles(files);
        });
        
        this.dropzone.addEventListener('click', e => {
            if (e.target.tagName !== 'INPUT') {
                this.fileInput.click();
            }
        });
        
        this.fileInput.addEventListener('change', e => {
            this.handleFiles(e.target.files);
        });
    }
    
    handleFiles(files) {
        [...files].forEach(file => {
            if (file.size > this.maxFileSize) {
                this.showToast(`"${file.name}" exceeds max size of ${this.formatSize(this.maxFileSize)}`, 'danger');
                return;
            }
            this.addFilePreview(file);
        });
    }
    
    addFilePreview(file) {
        const id = 'file-' + Date.now() + '-' + Math.random().toString(36).substr(2, 9);
        const item = document.createElement('div');
        item.className = 'enhanced-file-item';
        item.dataset.id = id;
        
        const icon = this.getFileIcon(file.name);
        const isImage = this.isImage(file.name);
        
        item.innerHTML = `
            <div class="file-item-preview">
                ${isImage ? `<img src="" alt="${file.name}" class="preview-thumb" data-file-id="${id}">` : `<div class="file-type-icon">${icon}</div>`}
            </div>
            <div class="file-item-info">
                <div class="file-item-name" title="${file.name}">${file.name}</div>
                <div class="file-item-size">${this.formatSize(file.size)}</div>
                <div class="file-item-progress">
                    <div class="progress-fill"></div>
                </div>
            </div>
            <div class="file-item-actions">
                <button type="button" class="btn btn-sm btn-outline-primary preview-btn" title="Preview" style="display:none;">
                    <i class="bi bi-eye"></i>
                </button>
                <button type="button" class="btn btn-sm btn-outline-danger remove-btn" title="Remove">
                    <i class="bi bi-x-lg"></i>
                </button>
            </div>
        `;
        
        this.fileList.appendChild(item);
        
        if (isImage) {
            const reader = new FileReader();
            reader.onload = e => {
                const thumb = item.querySelector('.preview-thumb');
                if (thumb) {
                    thumb.src = e.target.result;
                    thumb.addEventListener('click', () => this.showPreviewModal(e.target.result, file.name, 'image'));
                }
                const previewBtn = item.querySelector('.preview-btn');
                if (previewBtn) {
                    previewBtn.style.display = 'inline-block';
                    previewBtn.addEventListener('click', () => this.showPreviewModal(e.target.result, file.name, 'image'));
                }
            };
            reader.readAsDataURL(file);
        }
        
        item.querySelector('.remove-btn').addEventListener('click', () => {
            item.remove();
            this.previewFiles = this.previewFiles.filter(f => f.id !== id);
            this.onRemove(id);
        });
        
        this.previewFiles.push({ id, file, element: item });
        this.onUpload(file, id);
    }
    
    getFileIcon(filename) {
        const ext = filename.split('.').pop().toLowerCase();
        const icons = {
            'pdf': '<i class="bi bi-file-pdf text-danger"></i>',
            'doc': '<i class="bi bi-file-word text-primary"></i>',
            'docx': '<i class="bi bi-file-word text-primary"></i>',
            'xls': '<i class="bi bi-file-excel text-success"></i>',
            'xlsx': '<i class="bi bi-file-excel text-success"></i>',
            'txt': '<i class="bi bi-file-text text-secondary"></i>',
            'zip': '<i class="bi bi-file-zip text-warning"></i>',
            'csv': '<i class="bi bi-file-spreadsheet text-success"></i>'
        };
        return icons[ext] || '<i class="bi bi-file-earmark text-secondary"></i>';
    }
    
    isImage(filename) {
        const ext = filename.split('.').pop().toLowerCase();
        return ['jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp'].includes(ext);
    }
    
    formatSize(bytes) {
        if (bytes < 1024) return bytes + ' B';
        if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB';
        return (bytes / (1024 * 1024)).toFixed(1) + ' MB';
    }
    
    showPreviewModal(src, filename, type) {
        let modal = document.getElementById('enhanced-preview-modal');
        if (!modal) {
            modal = document.createElement('div');
            modal.id = 'enhanced-preview-modal';
            modal.className = 'enhanced-preview-modal';
            modal.innerHTML = `
                <div class="preview-modal-backdrop"></div>
                <div class="preview-modal-content">
                    <div class="preview-modal-header">
                        <h5 class="preview-modal-title"></h5>
                        <button type="button" class="btn-close btn-close-white" data-dismiss="preview-modal"></button>
                    </div>
                    <div class="preview-modal-body"></div>
                    <div class="preview-modal-footer">
                        <a href="" class="btn btn-primary" download target="_blank">
                            <i class="bi bi-download me-1"></i>Download
                        </a>
                        <button type="button" class="btn btn-secondary" data-dismiss="preview-modal">Close</button>
                    </div>
                </div>
            `;
            document.body.appendChild(modal);
            
            modal.querySelector('.preview-modal-backdrop').addEventListener('click', () => this.hidePreviewModal());
            modal.querySelectorAll('[data-dismiss="preview-modal"]').forEach(btn => {
                btn.addEventListener('click', () => this.hidePreviewModal());
            });
        }
        
        const title = modal.querySelector('.preview-modal-title');
        const body = modal.querySelector('.preview-modal-body');
        const downloadBtn = modal.querySelector('.preview-modal-footer a');
        
        title.textContent = filename;
        downloadBtn.href = src;
        
        if (type === 'image') {
            body.innerHTML = `<img src="${src}" alt="${filename}" class="preview-image">`;
        } else if (type === 'pdf') {
            body.innerHTML = `<iframe src="${src}" class="preview-pdf"></iframe>`;
        } else {
            body.innerHTML = `<div class="preview-unsupported"><i class="bi bi-file-earmark fs-1"></i><p>Preview not available</p></div>`;
        }
        
        modal.classList.add('show');
        document.body.style.overflow = 'hidden';
    }
    
    hidePreviewModal() {
        const modal = document.getElementById('enhanced-preview-modal');
        if (modal) {
            modal.classList.remove('show');
            document.body.style.overflow = '';
        }
    }
    
    showToast(message, type = 'info') {
        const toast = document.createElement('div');
        toast.className = `alert alert-${type} position-fixed`;
        toast.style.cssText = 'top: 20px; right: 20px; z-index: 10000; max-width: 350px;';
        toast.innerHTML = `<i class="bi bi-${type === 'danger' ? 'exclamation-circle' : 'info-circle'} me-2"></i>${message}`;
        document.body.appendChild(toast);
        setTimeout(() => toast.remove(), 4000);
    }
    
    getFiles() {
        return this.previewFiles.map(p => p.file);
    }
    
    clear() {
        this.fileList.innerHTML = '';
        this.previewFiles = [];
    }
    
    updateProgress(fileId, percent) {
        const item = this.fileList.querySelector(`[data-id="${fileId}"]`);
        if (item) {
            const fill = item.querySelector('.progress-fill');
            if (fill) {
                fill.style.width = percent + '%';
                if (percent >= 100) {
                    fill.classList.add('complete');
                }
            }
        }
    }
    
    markComplete(fileId, url) {
        const item = this.fileList.querySelector(`[data-id="${fileId}"]`);
        if (item) {
            item.classList.add('uploaded');
            const previewBtn = item.querySelector('.preview-btn');
            if (previewBtn && url) {
                previewBtn.style.display = 'inline-block';
                previewBtn.addEventListener('click', () => {
                    const ext = url.split('.').pop().toLowerCase();
                    const type = this.isImage(url) ? 'image' : (ext === 'pdf' ? 'pdf' : 'other');
                    this.showPreviewModal(url, item.querySelector('.file-item-name').textContent, type);
                });
            }
        }
    }
    
    markError(fileId, message) {
        const item = this.fileList.querySelector(`[data-id="${fileId}"]`);
        if (item) {
            item.classList.add('error');
            const info = item.querySelector('.file-item-info');
            if (info) {
                const errorMsg = document.createElement('div');
                errorMsg.className = 'file-item-error text-danger small';
                errorMsg.textContent = message;
                info.appendChild(errorMsg);
            }
        }
    }
}

class DocumentPreviewModal {
    constructor() {
        this.modal = null;
        this.init();
    }
    
    init() {
        if (document.getElementById('doc-preview-modal')) return;
        
        const modal = document.createElement('div');
        modal.id = 'doc-preview-modal';
        modal.className = 'enhanced-preview-modal';
        modal.innerHTML = `
            <div class="preview-modal-backdrop"></div>
            <div class="preview-modal-content">
                <div class="preview-modal-header">
                    <h5 class="preview-modal-title">Document Preview</h5>
                    <button type="button" class="btn-close btn-close-white" data-dismiss="modal"></button>
                </div>
                <div class="preview-modal-body"></div>
                <div class="preview-modal-footer">
                    <a href="" class="btn btn-primary" download target="_blank">
                        <i class="bi bi-download me-1"></i>Download
                    </a>
                    <a href="" class="btn btn-outline-primary" target="_blank">
                        <i class="bi bi-box-arrow-up-right me-1"></i>Open in New Tab
                    </a>
                    <button type="button" class="btn btn-secondary" data-dismiss="modal">Close</button>
                </div>
            </div>
        `;
        document.body.appendChild(modal);
        this.modal = modal;
        
        modal.querySelector('.preview-modal-backdrop').addEventListener('click', () => this.hide());
        modal.querySelectorAll('[data-dismiss="modal"]').forEach(btn => {
            btn.addEventListener('click', () => this.hide());
        });
        
        document.addEventListener('keydown', e => {
            if (e.key === 'Escape' && this.modal.classList.contains('show')) {
                this.hide();
            }
        });
    }
    
    show(url, filename) {
        if (!this.modal) this.init();
        
        const title = this.modal.querySelector('.preview-modal-title');
        const body = this.modal.querySelector('.preview-modal-body');
        const downloadBtn = this.modal.querySelector('.preview-modal-footer a[download]');
        const openBtn = this.modal.querySelector('.preview-modal-footer a:not([download])');
        
        title.textContent = filename || 'Document Preview';
        downloadBtn.href = url;
        openBtn.href = url;
        
        const ext = (filename || url).split('.').pop().toLowerCase();
        
        if (['jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp', 'svg'].includes(ext)) {
            body.innerHTML = `<img src="${url}" alt="${filename}" class="preview-image">`;
        } else if (ext === 'pdf') {
            body.innerHTML = `<iframe src="${url}#toolbar=1&navpanes=0" class="preview-pdf"></iframe>`;
        } else if (['mp4', 'webm', 'ogg'].includes(ext)) {
            body.innerHTML = `<video src="${url}" controls class="preview-video"></video>`;
        } else if (['mp3', 'wav', 'ogg'].includes(ext)) {
            body.innerHTML = `<audio src="${url}" controls class="preview-audio"></audio>`;
        } else {
            body.innerHTML = `
                <div class="preview-unsupported">
                    <div class="preview-icon">${this.getFileIcon(ext)}</div>
                    <h5>${filename || 'Document'}</h5>
                    <p class="text-muted">Preview not available for this file type</p>
                    <a href="${url}" class="btn btn-primary mt-3" download>
                        <i class="bi bi-download me-1"></i>Download File
                    </a>
                </div>
            `;
        }
        
        this.modal.classList.add('show');
        document.body.style.overflow = 'hidden';
    }
    
    hide() {
        if (this.modal) {
            this.modal.classList.remove('show');
            document.body.style.overflow = '';
        }
    }
    
    getFileIcon(ext) {
        const icons = {
            'pdf': '<i class="bi bi-file-pdf text-danger" style="font-size: 4rem;"></i>',
            'doc': '<i class="bi bi-file-word text-primary" style="font-size: 4rem;"></i>',
            'docx': '<i class="bi bi-file-word text-primary" style="font-size: 4rem;"></i>',
            'xls': '<i class="bi bi-file-excel text-success" style="font-size: 4rem;"></i>',
            'xlsx': '<i class="bi bi-file-excel text-success" style="font-size: 4rem;"></i>',
            'ppt': '<i class="bi bi-file-ppt text-warning" style="font-size: 4rem;"></i>',
            'pptx': '<i class="bi bi-file-ppt text-warning" style="font-size: 4rem;"></i>',
            'txt': '<i class="bi bi-file-text text-secondary" style="font-size: 4rem;"></i>',
            'zip': '<i class="bi bi-file-zip text-warning" style="font-size: 4rem;"></i>',
            'rar': '<i class="bi bi-file-zip text-warning" style="font-size: 4rem;"></i>'
        };
        return icons[ext] || '<i class="bi bi-file-earmark" style="font-size: 4rem;"></i>';
    }
}

window.FileManager = FileManager;
window.EnhancedFileUploader = EnhancedFileUploader;
window.DocumentPreviewModal = DocumentPreviewModal;

document.addEventListener('DOMContentLoaded', function() {
    window.docPreview = new DocumentPreviewModal();
    
    document.querySelectorAll('[data-preview-doc]').forEach(el => {
        el.addEventListener('click', function(e) {
            e.preventDefault();
            const url = this.getAttribute('data-preview-doc') || this.href;
            const filename = this.getAttribute('data-filename') || url.split('/').pop();
            window.docPreview.show(url, filename);
        });
    });
});
