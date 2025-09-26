// Global variables
let uploadedFiles = [];
let searchResults = [];
let systemStats = {};
let activityStats = {
    uploadSessions: 0,
    searchQueries: 0,
    duplicatesFound: 0
};

// Initialize the application
document.addEventListener('DOMContentLoaded', function() {
    initializeTabs();
    initializeUpload();
    initializeSearch();
    initializeDuplicates();
    loadSystemStats();
    loadActivityStats();
    
    // Load stats periodically
    setInterval(loadSystemStats, 30000);
});

// Tab functionality
function initializeTabs() {
    const tabBtns = document.querySelectorAll('.tab-btn');
    const tabContents = document.querySelectorAll('.tab-content');
    
    tabBtns.forEach(btn => {
        btn.addEventListener('click', () => {
            const tabId = btn.getAttribute('data-tab');
            
            // Remove active class from all tabs
            tabBtns.forEach(b => b.classList.remove('active'));
            tabContents.forEach(c => c.classList.add('hidden'));
            
            // Add active class to clicked tab and show content
            btn.classList.add('active');
            document.getElementById(tabId + '-tab').classList.remove('hidden');
            
            // Load tab-specific data
            if (tabId === 'stats') {
                loadSystemStats();
            } else if (tabId === 'duplicates') {
                document.getElementById('duplicatesResults').innerHTML = '';
            }
        });
    });
}

// Upload functionality
function initializeUpload() {
    const uploadArea = document.getElementById('uploadArea');
    const fileInput = document.getElementById('fileInput');
    
    // Drag and drop
    uploadArea.addEventListener('dragover', (e) => {
        e.preventDefault();
        uploadArea.classList.add('dragover');
    });
    
    uploadArea.addEventListener('dragleave', () => {
        uploadArea.classList.remove('dragover');
    });
    
    uploadArea.addEventListener('drop', (e) => {
        e.preventDefault();
        uploadArea.classList.remove('dragover');
        const files = Array.from(e.dataTransfer.files);
        handleFileUpload(files);
    });
    
    // File input change
    fileInput.addEventListener('change', (e) => {
        const files = Array.from(e.target.files);
        handleFileUpload(files);
    });
    
    // Click to upload
    uploadArea.addEventListener('click', () => {
        fileInput.click();
    });
}

// Handle file upload
async function handleFileUpload(files) {
    if (files.length === 0) return;
    
    const checkDuplicates = document.getElementById('checkDuplicates').checked;
    
    showLoading('Uploading images...');
    
    try {
        let successCount = 0;
        let duplicateCount = 0;
        let errorCount = 0;
        
        for (const file of files) {
            if (!file.type.startsWith('image/')) {
                showToast(`${file.name} is not an image file`, 'error');
                errorCount++;
                continue;
            }
            
            const formData = new FormData();
            formData.append('file', file);
            formData.append('check_for_duplicates', checkDuplicates);
            
            try {
                const response = await fetch('/upload', {
                    method: 'POST',
                    body: formData
                });
                
                const result = await response.json();
                
                if (response.ok) {
                    if (result.document_id) {
                        successCount++;
                    } else {
                        duplicateCount++;
                    }
                } else {
                    throw new Error(result.detail || 'Upload failed');
                }
            } catch (error) {
                console.error('Upload error:', error);
                errorCount++;
            }
        }
        
        // Show summary
        let message = '';
        if (successCount > 0) message += `${successCount} images uploaded successfully. `;
        if (duplicateCount > 0) message += `${duplicateCount} duplicates skipped. `;
        if (errorCount > 0) message += `${errorCount} failed.`;
        
        showToast(message || 'Upload completed', successCount > 0 ? 'success' : 'warning');
        
        // Update stats
        activityStats.uploadSessions++;
        updateActivityStats();
        loadSystemStats();
        
    } catch (error) {
        console.error('Upload error:', error);
        showToast('Upload failed: ' + error.message, 'error');
    } finally {
        hideLoading();
    }
}

// Search functionality
function initializeSearch() {
    const searchBtn = document.getElementById('searchBtn');
    const unlimitedCheckbox = document.getElementById('unlimitedResults');
    const maxResultsInput = document.getElementById('maxResults');
    
    searchBtn.addEventListener('click', performSearch);
    
    // Handle unlimited results checkbox
    unlimitedCheckbox.addEventListener('change', function() {
        if (this.checked) {
            maxResultsInput.disabled = true;
            maxResultsInput.style.opacity = '0.5';
            maxResultsInput.placeholder = 'Unlimited';
        } else {
            maxResultsInput.disabled = false;
            maxResultsInput.style.opacity = '1';
            maxResultsInput.placeholder = 'e.g. 10';
        }
    });
}

// Perform similarity search
async function performSearch() {
    const queryImage = document.getElementById('queryImage').files[0];
    const maxResultsInput = document.getElementById('maxResults');
    const unlimitedResults = document.getElementById('unlimitedResults').checked;
    const maxResults = unlimitedResults ? null : parseInt(maxResultsInput.value);
    const minScore = parseFloat(document.getElementById('minScore').value);
    
    if (!queryImage) {
        showToast('Please select a query image', 'warning');
        return;
    }
    
    // Validate parameters only when not unlimited
    if (!unlimitedResults) {
        if (isNaN(maxResults) || maxResults < 1) {
            showToast('Max Results must be a positive number when not unlimited', 'warning');
            return;
        }
    }
    
    if (isNaN(minScore) || minScore < 0 || minScore > 1) {
        showToast('Min Similarity must be between 0 and 1', 'warning');
        return;
    }
    
    showLoading('Searching for similar images...');
    
    try {
        const formData = new FormData();
        formData.append('file', queryImage);
        if (maxResults !== null) {
            formData.append('k', maxResults);
        }
        // Note: when k is not appended, backend treats it as unlimited (None)
        formData.append('min_score', minScore);
        
        const response = await fetch('/search', {
            method: 'POST',
            body: formData
        });
        
        const result = await response.json();
        
        if (response.ok) {
            searchResults = result.results || [];
            displaySearchResults(result);
            
            activityStats.searchQueries++;
            updateActivityStats();
            
            const maxResultsText = maxResults === null ? 'unlimited' : maxResults;
            showToast(`Found ${searchResults.length} similar images (max: ${maxResultsText}, min similarity: ${(minScore * 100).toFixed(0)}%)`, 'success');
        } else {
            throw new Error(result.detail || 'Search failed');
        }
        
    } catch (error) {
        console.error('Search error:', error);
        showToast('Search failed: ' + error.message, 'error');
    } finally {
        hideLoading();
    }
}

// Display search results
function displaySearchResults(data) {
    const resultsSection = document.getElementById('resultsSection');
    const resultsGrid = document.getElementById('resultsGrid');
    
    resultsSection.classList.remove('hidden');
    resultsGrid.innerHTML = '';
    
    if (data.results && data.results.length > 0) {
        data.results.forEach(result => {
            const resultItem = createResultItem(result);
            resultsGrid.appendChild(resultItem);
        });
    } else {
        resultsGrid.innerHTML = '<div class="col-span-full text-center text-gray-500 py-8">No similar images found</div>';
    }
}

// Create result item element
function createResultItem(result) {
    const item = document.createElement('div');
    item.className = 'bg-white rounded-xl overflow-hidden shadow-lg hover:shadow-xl hover:scale-105 transition-all duration-200';
    
    const imageUrl = result.static_url || `/uploads/${result.image_name}`;
    const score = (result.score * 100).toFixed(1);
    const category = result.metadata?.category || 'unknown';
    
    item.innerHTML = `
        <img src="${imageUrl}" alt="${result.image_name}" class="w-full h-40 object-cover" 
             onerror="this.src='data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMjAwIiBoZWlnaHQ9IjE2MCIgdmlld0JveD0iMCAwIDIwMCAxNjAiIGZpbGw9Im5vbmUiIHhtbG5zPSJodHRwOi8vd3d3LnczLm9yZy8yMDAwL3N2ZyI+CjxyZWN0IHdpZHRoPSIyMDAiIGhlaWdodD0iMTYwIiBmaWxsPSIjRjNGNEY2Ii8+CjxwYXRoIGQ9Ik0xMDAgODBMMTEwIDkwSDkwTDEwMCA4MFoiIGZpbGw9IiM5Q0EzQUYiLz4KPHN2Zz4K'">
        <div class="p-4">
            <div class="flex items-center justify-between mb-2">
                <span class="bg-gradient-to-r from-primary to-secondary text-white px-2 py-1 rounded-full text-xs font-medium">
                    ${score}%
                </span>
                <span class="text-xs text-gray-500 capitalize">${category}</span>
            </div>
            <h3 class="font-medium text-gray-800 text-sm truncate">${result.image_name}</h3>
        </div>
    `;
    
    return item;
}

// Duplicates functionality
function initializeDuplicates() {
    const findDuplicatesBtn = document.getElementById('findDuplicatesBtn');
    findDuplicatesBtn.addEventListener('click', findDuplicates);
}

// Find duplicate images
async function findDuplicates() {
    const threshold = parseFloat(document.getElementById('duplicateThreshold').value);
    
    showLoading('Finding duplicate images...');
    
    try {
        const response = await fetch(`/duplicates?threshold=${threshold}`);
        const result = await response.json();
        
        if (response.ok) {
            displayDuplicates(result);
            
            activityStats.duplicatesFound = result.duplicate_groups || 0;
            updateActivityStats();
            
            showToast(`Found ${result.duplicate_groups} duplicate groups`, 'success');
        } else {
            throw new Error(result.detail || 'Failed to find duplicates');
        }
        
    } catch (error) {
        console.error('Duplicates error:', error);
        showToast('Failed to find duplicates: ' + error.message, 'error');
    } finally {
        hideLoading();
    }
}

// Display duplicate groups
function displayDuplicates(data) {
    const duplicatesResults = document.getElementById('duplicatesResults');
    duplicatesResults.innerHTML = '';
    
    if (data.duplicates && data.duplicates.length > 0) {
        data.duplicates.forEach((group, index) => {
            const groupElement = createDuplicateGroup(group, index + 1);
            duplicatesResults.appendChild(groupElement);
        });
    } else {
        duplicatesResults.innerHTML = '<div class="text-center text-gray-500 py-8">No duplicate groups found</div>';
    }
}

// Create duplicate group element
function createDuplicateGroup(group, groupNumber) {
    const groupDiv = document.createElement('div');
    groupDiv.className = 'bg-white rounded-xl p-6 shadow-lg mb-4';
    
    groupDiv.innerHTML = `
        <h4 class="text-lg font-bold text-gray-800 mb-4 flex items-center gap-2">
            <i class="fas fa-clone text-primary"></i>
            Group ${groupNumber} (${group.length} images)
        </h4>
        <div class="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-4" id="group-${groupNumber}">
        </div>
    `;
    
    const imagesContainer = groupDiv.querySelector(`#group-${groupNumber}`);
    
    group.forEach(item => {
        const imageDiv = document.createElement('div');
        imageDiv.className = 'text-center';
        
        const imageUrl = item.static_url || `/uploads/${item.image_name}`;
        const score = item.score !== 'base' ? (item.score * 100).toFixed(1) + '%' : 'Base';
        
        imageDiv.innerHTML = `
            <img src="${imageUrl}" alt="${item.image_name}" 
                 class="w-full h-24 object-cover rounded-lg mb-2 hover:scale-105 transition-transform duration-200"
                 onerror="this.src='data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMTAwIiBoZWlnaHQ9IjEwMCIgdmlld0JveD0iMCAwIDEwMCAxMDAiIGZpbGw9Im5vbmUiIHhtbG5zPSJodHRwOi8vd3d3LnczLm9yZy8yMDAwL3N2ZyI+CjxyZWN0IHdpZHRoPSIxMDAiIGhlaWdodD0iMTAwIiBmaWxsPSIjRjNGNEY2Ii8+CjxwYXRoIGQ9Ik01MCA1MEw1NSA1NUg0NUw1MCA1MFoiIGZpbGw9IiM5Q0EzQUYiLz4KPHN2Zz4K'">
            <div class="text-xs font-medium text-gray-800 truncate">${item.image_name || 'Unknown'}</div>
            <div class="text-xs text-gray-500">${score}</div>
        `;
        
        imagesContainer.appendChild(imageDiv);
    });
    
    return groupDiv;
}

// Load system statistics
async function loadSystemStats() {
    try {
        const response = await fetch('/stats');
        const stats = await response.json();
        
        if (response.ok) {
            systemStats = stats;
            updateSystemStats();
        }
    } catch (error) {
        console.error('Failed to load system stats:', error);
    }
}

// Update system statistics display
function updateSystemStats() {
    const totalImages = systemStats.index_info?.document_count || 0;
    const systemStatus = systemStats.index_info?.exists ? 'Online' : 'Offline';
    
    document.getElementById('totalImages').textContent = totalImages;
    document.getElementById('systemStatus').textContent = systemStatus;
    
    // Update stats tab
    const indexStats = document.getElementById('indexStats');
    const modelStats = document.getElementById('modelStats');
    
    if (indexStats) {
        indexStats.innerHTML = `
            <div class="flex justify-between"><span>Documents:</span><span class="font-medium">${systemStats.index_info?.document_count || 0}</span></div>
            <div class="flex justify-between"><span>Index exists:</span><span class="font-medium">${systemStats.index_info?.exists ? 'Yes' : 'No'}</span></div>
            <div class="flex justify-between"><span>Size:</span><span class="font-medium">${formatBytes(systemStats.index_info?.size_in_bytes || 0)}</span></div>
        `;
    }
    
    if (modelStats) {
        modelStats.innerHTML = `
            <div class="flex justify-between"><span>Model:</span><span class="font-medium text-xs">${systemStats.model_name || 'Unknown'}</span></div>
            <div class="flex justify-between"><span>Device:</span><span class="font-medium">${systemStats.device || 'Unknown'}</span></div>
            <div class="flex justify-between"><span>Feature dim:</span><span class="font-medium">${systemStats.feature_dimension || 0}</span></div>
        `;
    }
}

// Load and update activity statistics
function loadActivityStats() {
    const saved = localStorage.getItem('activityStats');
    if (saved) {
        activityStats = JSON.parse(saved);
        updateActivityStats();
    }
}

function updateActivityStats() {
    document.getElementById('uploadSessions').textContent = activityStats.uploadSessions;
    document.getElementById('searchQueries').textContent = activityStats.searchQueries;
    document.getElementById('duplicatesFound').textContent = activityStats.duplicatesFound;
    document.getElementById('duplicateGroups').textContent = activityStats.duplicatesFound;
    
    localStorage.setItem('activityStats', JSON.stringify(activityStats));
}

// Utility functions
function showLoading(message = 'Loading...') {
    const overlay = document.getElementById('loadingOverlay');
    const text = document.getElementById('loadingText');
    text.textContent = message;
    overlay.classList.remove('hidden');
}

function hideLoading() {
    const overlay = document.getElementById('loadingOverlay');
    overlay.classList.add('hidden');
}

function showToast(message, type = 'success') {
    const container = document.getElementById('toastContainer');
    const toast = document.createElement('div');
    
    const bgColors = {
        success: 'bg-green-500',
        error: 'bg-red-500',
        warning: 'bg-yellow-500',
        info: 'bg-blue-500'
    };
    
    toast.className = `${bgColors[type]} text-white px-4 py-3 rounded-lg shadow-lg animate-pulse max-w-sm`;
    toast.textContent = message;
    
    container.appendChild(toast);
    
    // Auto remove after 5 seconds
    setTimeout(() => {
        if (toast.parentNode) {
            toast.style.transform = 'translateX(100%)';
            toast.style.opacity = '0';
            setTimeout(() => {
                if (toast.parentNode) {
                    toast.parentNode.removeChild(toast);
                }
            }, 300);
        }
    }, 5000);
}

function formatBytes(bytes, decimals = 2) {
    if (bytes === 0) return '0 Bytes';
    
    const k = 1024;
    const dm = decimals < 0 ? 0 : decimals;
    const sizes = ['Bytes', 'KB', 'MB', 'GB', 'TB'];
    
    const i = Math.floor(Math.log(bytes) / Math.log(k));
    
    return parseFloat((bytes / Math.pow(k, i)).toFixed(dm)) + ' ' + sizes[i];
}

// Check system health on page load
async function checkSystemHealth() {
    try {
        const response = await fetch('/health');
        const health = await response.json();
        
        if (health.status === 'healthy') {
            showToast('System is ready! 🚀', 'success');
        } else {
            showToast('System health check failed', 'warning');
        }
    } catch (error) {
        showToast('Cannot connect to the server', 'error');
    }
}

// Initialize health check
setTimeout(checkSystemHealth, 1000);