// Global variables
let uploadedFiles = [];
let searchResults = [];
let systemStats = {};
let availableIndexes = [];
let currentIndexData = null;
let availableModels = {};
let queryImageInfo = null; // Store query image for comparison view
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
    initializeIndexManagement();
    loadSystemStats();
    loadActivityStats();
    loadAvailableIndexes();
    loadAvailableModels();
    
    // Load stats periodically
    setInterval(loadSystemStats, 30000);
    setInterval(loadAvailableIndexes, 60000); // Refresh indexes every minute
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
            } else if (tabId === 'indexes') {
                loadAvailableIndexes();
                loadCurrentIndexInfo();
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
    
    // Initialize advanced options toggle
    initializeAdvancedSearchOptions();
}

function initializeAdvancedSearchOptions() {
    const toggleBtn = document.getElementById('toggleAdvancedOptions');
    const advancedOptions = document.getElementById('advancedSearchOptions');
    const toggleText = document.getElementById('advancedToggleText');
    const toggleIcon = document.getElementById('advancedToggleIcon');
    
    if (toggleBtn && advancedOptions) {
        toggleBtn.addEventListener('click', function() {
            const isHidden = advancedOptions.classList.contains('hidden');
            
            if (isHidden) {
                advancedOptions.classList.remove('hidden');
                toggleText.textContent = 'Hide Advanced';
                toggleIcon.classList.remove('fa-chevron-down');
                toggleIcon.classList.add('fa-chevron-up');
            } else {
                advancedOptions.classList.add('hidden');
                toggleText.textContent = 'Show Advanced';
                toggleIcon.classList.remove('fa-chevron-up');
                toggleIcon.classList.add('fa-chevron-down');
            }
        });
    }
    
    // Initialize LSH search controls
    initializeLSHControls();
}

function initializeLSHControls() {
    const lshRadios = document.querySelectorAll('input[name="lshSearch"]');
    const lshDescription = document.getElementById('lshDescription');
    const lshStatus = document.getElementById('lshStatus');
    const lshStatusText = document.getElementById('lshStatusText');
    
    // Update description based on selection
    function updateLSHDescription() {
        const selectedValue = document.querySelector('input[name="lshSearch"]:checked').value;
        
        switch(selectedValue) {
            case 'auto':
                lshDescription.textContent = 'Auto-detects optimal method based on dataset size';
                break;
            case 'force':
                lshDescription.textContent = 'Forces LSH search for maximum speed on large datasets (30M+ images)';
                break;
            case 'disable':
                lshDescription.textContent = 'Uses standard Elasticsearch search only (good for smaller datasets)';
                break;
        }
    }
    
    // Add event listeners to radio buttons
    lshRadios.forEach(radio => {
        radio.addEventListener('change', updateLSHDescription);
    });
    
    // Check LSH availability and dataset size
    checkLSHAvailability();
}

async function checkLSHAvailability() {
    const lshStatus = document.getElementById('lshStatus');
    const lshStatusText = document.getElementById('lshStatusText');
    
    try {
        // Check search stats for LSH availability and dataset size
        const response = await fetch('/search/stats');
        if (response.ok) {
            const data = await response.json();
            const stats = data.stats;
            
            const lshAvailable = stats.enhanced_search_engine?.lsh_search_engine_available || false;
            const datasetSize = stats.dataset_size || 0;
            const recommendedMethod = stats.recommended_search_method || 'Elasticsearch';
            
            lshStatus.classList.remove('hidden');
            
            if (lshAvailable) {
                if (datasetSize >= 100000) {
                    lshStatusText.innerHTML = `
                        <span class="text-green-600">
                            LSH available • ${datasetSize.toLocaleString()} images • 
                            Recommended: ${recommendedMethod}
                        </span>
                    `;
                } else {
                    lshStatusText.innerHTML = `
                        <span class="text-blue-600">
                            LSH available • ${datasetSize.toLocaleString()} images • 
                            Standard search optimal
                        </span>
                    `;
                }
            } else {
                lshStatusText.innerHTML = `
                    <span class="text-amber-600">
                        LSH not available • Install datasketch for 30M+ scale
                    </span>
                `;
            }
        }
    } catch (error) {
        console.warn('Could not check LSH availability:', error);
        lshStatusText.textContent = 'LSH status unknown';
    }
}

// Perform similarity search
async function performSearch() {
    const queryImage = document.getElementById('queryImage').files[0];
    const maxResultsInput = document.getElementById('maxResults');
    const unlimitedResults = document.getElementById('unlimitedResults').checked;
    const maxResults = unlimitedResults ? null : parseInt(maxResultsInput.value);
    const minScore = parseFloat(document.getElementById('minScore').value);
    
    // Get advanced options
    const similarityMetric = document.getElementById('similarityMetric')?.value || 'weighted';
    const categoryFilter = document.getElementById('categoryFilter')?.value || '';
    const minQualityScore = parseFloat(document.getElementById('minQualityScore')?.value || '0.1');
    const enableCategoryBoost = document.getElementById('enableCategoryBoost')?.checked !== false;
    const enableReranking = document.getElementById('enableReranking')?.checked !== false;
    
    // Get LSH search option
    const lshSearchOption = document.querySelector('input[name="lshSearch"]:checked')?.value || 'auto';
    const forceLshSearch = lshSearchOption === 'force' ? true : 
                          lshSearchOption === 'disable' ? false : null;
    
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
    
    if (isNaN(minQualityScore) || minQualityScore < 0 || minQualityScore > 1) {
        showToast('Min Quality Score must be between 0 and 1', 'warning');
        return;
    }
    
    showProgressiveLoading('Searching for similar images...', [
        'Extracting image features...',
        'Finding LSH candidates...',
        'Refining with Elasticsearch...',
        'Ranking results...'
    ]);
    
    try {
        // Clean up previous query image URL if it exists
        if (queryImageInfo && queryImageInfo.url) {
            URL.revokeObjectURL(queryImageInfo.url);
        }
        
        // Store query image info for comparison view
        queryImageInfo = {
            file: queryImage,
            name: queryImage.name,
            url: URL.createObjectURL(queryImage)
        };
        
        const formData = new FormData();
        formData.append('file', queryImage);
        if (maxResults !== null) {
            formData.append('k', maxResults);
        }
        // Note: when k is not appended, backend treats it as unlimited (None)
        formData.append('min_score', minScore);
        
        // Add advanced search parameters
        formData.append('similarity_metric', similarityMetric);
        if (categoryFilter) {
            formData.append('category_filter', categoryFilter);
        }
        formData.append('min_quality_score', minQualityScore);
        formData.append('enable_category_boost', enableCategoryBoost);
        formData.append('enable_reranking', enableReranking);
        
        // Add LSH search parameter
        if (forceLshSearch !== null) {
            formData.append('force_lsh_search', forceLshSearch);
        }
        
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
        
        // Clean up query image URL on error
        if (queryImageInfo && queryImageInfo.url) {
            URL.revokeObjectURL(queryImageInfo.url);
            queryImageInfo = null;
        }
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
    
    // Update search metadata
    updateSearchMetadata(data);
    
    if (data.results && data.results.length > 0) {
        data.results.forEach(result => {
            const resultItem = createResultItem(result);
            resultsGrid.appendChild(resultItem);
        });
    } else {
        resultsGrid.innerHTML = '<div class="col-span-full text-center text-gray-500 py-8">No similar images found</div>';
    }
}

// Update search metadata display
function updateSearchMetadata(data) {
    const resultCount = document.getElementById('resultCount');
    const datasetSize = document.getElementById('datasetSize');
    const searchMethod = document.getElementById('searchMethod');
    const performanceStatus = document.getElementById('performanceStatus');
    const searchDetails = document.getElementById('searchDetails');
    
    // Update basic counts
    if (resultCount) resultCount.textContent = data.results_count || 0;
    
    // Update dataset size
    if (datasetSize) {
        const size = data.dataset_size;
        if (size && size !== 'unknown') {
            datasetSize.textContent = typeof size === 'number' ? size.toLocaleString() : size;
        } else {
            datasetSize.textContent = 'Unknown';
        }
    }
    
    // Update search method with visual indicators
    if (searchMethod) {
        const method = data.search_method || 'standard_elasticsearch';
        let methodText = '';
        let methodClass = '';
        
        switch (method) {
            case 'lsh_hybrid':
                methodText = 'LSH + Elasticsearch';
                methodClass = 'text-green-600';
                break;
            case 'elasticsearch_fallback':
                methodText = 'ES (LSH fallback)';
                methodClass = 'text-yellow-600';
                break;
            case 'standard_elasticsearch':
            case 'es_standard':
            default:
                methodText = 'Standard Elasticsearch';
                methodClass = 'text-blue-600';
                break;
        }
        
        searchMethod.innerHTML = `<span class="${methodClass}">${methodText}</span>`;
    }
    
    // Update performance status
    if (performanceStatus) {
        const optimized = data.performance_optimized || false;
        const lshEnabled = data.lsh_enabled || false;
        const lshAvailable = data.lsh_available || false;
        
        let statusText = '';
        let statusClass = '';
        
        if (optimized && data.search_method && data.search_method.includes('lsh')) {
            statusText = 'Optimized';
            statusClass = 'text-green-600';
        } else if (lshAvailable && !lshEnabled) {
            statusText = 'Can optimize';
            statusClass = 'text-orange-600';
        } else if (!lshAvailable && data.dataset_size > 100000) {
            statusText = 'Needs LSH';
            statusClass = 'text-red-600';
        } else {
            statusText = 'Standard';
            statusClass = 'text-blue-600';
        }
        
        performanceStatus.innerHTML = `<span class="${statusClass}">${statusText}</span>`;
    }
    
    // Update detailed information
    if (searchDetails) {
        const details = [];
        
        if (data.features_used) {
            details.push(`Features: ${data.features_used}`);
        }
        
        if (data.similarity_metric) {
            details.push(`Similarity: ${data.similarity_metric}`);
        }
        
        if (data.min_score) {
            details.push(`Min Score: ${(data.min_score * 100).toFixed(0)}%`);
        }
        
        // Add performance hint based on dataset size and method
        if (data.dataset_size && typeof data.dataset_size === 'number') {
            if (data.dataset_size >= 1000000 && data.search_method === 'standard_elasticsearch') {
                details.push('💡 Tip: Enable LSH search for better performance on large datasets');
            } else if (data.dataset_size >= 100000 && !data.lsh_available) {
                details.push('💡 Tip: Install datasketch library for LSH optimization');
            } else if (data.search_method === 'lsh_hybrid') {
                details.push('🚀 Using optimized LSH search for maximum performance');
            }
        }
        
        searchDetails.textContent = details.join(' • ');
    }
}

// Create result item element with enhanced scoring details
function createResultItem(result) {
    const item = document.createElement('div');
    item.className = 'bg-white rounded-xl overflow-hidden shadow-lg hover:shadow-xl hover:scale-105 transition-all duration-200';
    
    const imageUrl = result.static_url || `/uploads/${result.image_name}`;
    const score = ((result.enhanced_score || result.score) * 100).toFixed(1);
    const category = result.metadata?.category || 'unknown';
    
    // Pure similarity - no extra details needed
    
    // Enhanced score indicator
    let scoreClass = 'from-primary to-secondary';
    const scoreValue = parseFloat(score);
    if (scoreValue >= 90) {
        scoreClass = 'from-green-500 to-green-600';
    } else if (scoreValue >= 80) {
        scoreClass = 'from-blue-500 to-blue-600';
    } else if (scoreValue >= 70) {
        scoreClass = 'from-yellow-500 to-yellow-600';
    } else {
        scoreClass = 'from-gray-500 to-gray-600';
    }
    
    item.innerHTML = `
        <img src="${imageUrl}" alt="${result.image_name}" class="w-full h-40 object-cover" 
             onerror="this.src='data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMjAwIiBoZWlnaHQ9IjE2MCIgdmlld0JveD0iMCAwIDIwMCAxNjAiIGZpbGw9Im5vbmUiIHhtbG5zPSJodHRwOi8vd3d3LnczLm9yZy8yMDAwL3N2ZyI+CjxyZWN0IHdpZHRoPSIyMDAiIGhlaWdodD0iMTYwIiBmaWxsPSIjRjNGNEY2Ii8+CjxwYXRoIGQ9Ik0xMDAgODBMMTEwIDkwSDkwTDEwMCA4MFoiIGZpbGw9IiM5Q0EzQUYiLz4KPHN2Zz4K'">
        <div class="p-4">
            <div class="flex items-center justify-between mb-2">
                <span class="bg-gradient-to-r ${scoreClass} text-white px-2 py-1 rounded-full text-xs font-medium flex items-center gap-1">
                    ${scoreValue >= 90 ? '🎯' : scoreValue >= 80 ? '🔥' : scoreValue >= 70 ? '✨' : '📊'} ${score}%
                </span>
                <span class="text-xs text-gray-500 capitalize">${category}</span>
            </div>
            <h3 class="font-medium text-gray-800 text-sm truncate" title="${result.image_name}">${result.image_name}</h3>
        </div>
    `;
    
    // Add click event for detailed view
    item.addEventListener('click', () => showResultDetails(result));
    
    return item;
}

// Show detailed result information
function showResultDetails(result) {
    const modal = document.createElement('div');
    modal.className = 'fixed inset-0 bg-black bg-opacity-50 flex items-center justify-center z-50';
    
    const imageUrl = result.static_url || `/uploads/${result.image_name}`;
    const score = ((result.enhanced_score || result.score) * 100).toFixed(1);
    
    // Simple similarity info
    const detailedScoring = `
        <div class="bg-gray-50 rounded-lg p-4 mt-4">
            <h4 class="font-medium text-gray-800 mb-3">Visual Similarity</h4>
            <div class="text-sm">
                <span class="text-gray-600">How similar this image looks to your query</span>
            </div>
        </div>
    `;
    
    // Build query image section
    let queryImageSection = '';
    if (queryImageInfo) {
        queryImageSection = `
            <div class="text-center">
                <h4 class="font-medium text-gray-800 mb-2">Your Query Image</h4>
                <img src="${queryImageInfo.url}" alt="${queryImageInfo.name}" class="w-full rounded-lg shadow-lg">
                <p class="text-xs text-gray-500 mt-2">${queryImageInfo.name}</p>
            </div>
        `;
    }

    modal.innerHTML = `
        <div class="bg-white rounded-lg p-6 max-w-4xl w-full mx-4 max-h-90vh overflow-y-auto">
            <div class="flex justify-between items-center mb-6">
                <h3 class="text-xl font-semibold">Image Comparison</h3>
                <button class="text-gray-500 hover:text-gray-700" onclick="this.closest('.fixed').remove()">
                    <i class="fas fa-times text-xl"></i>
                </button>
            </div>
            
            <div class="grid grid-cols-1 md:grid-cols-2 gap-8 mb-6">
                ${queryImageSection}
                
                <div class="text-center">
                    <h4 class="font-medium text-gray-800 mb-2">Similar Image Found</h4>
                    <img src="${imageUrl}" alt="${result.image_name}" class="w-full rounded-lg shadow-lg">
                    <p class="text-xs text-gray-500 mt-2">${result.image_name}</p>
                </div>
            </div>
            
            <div class="text-center border-t pt-6">
                <div class="mb-4">
                    <span class="text-lg text-gray-600">Visual Similarity:</span>
                    <span class="text-3xl font-bold text-primary ml-3">${score}%</span>
                </div>
                
                <div class="grid grid-cols-1 md:grid-cols-3 gap-4 text-sm bg-gray-50 rounded-lg p-4">
                    <div>
                        <span class="text-gray-600">Category:</span>
                        <span class="font-medium ml-1 capitalize">${result.metadata?.category || 'unknown'}</span>
                    </div>
                    <div>
                        <span class="text-gray-600">Search Method:</span>
                        <span class="font-medium ml-1">LSH + Elasticsearch</span>
                    </div>
                    <div>
                        <span class="text-gray-600">Algorithm:</span>
                        <span class="font-medium ml-1">AI Feature Matching</span>
                    </div>
                </div>
                
                ${detailedScoring}
            </div>
        </div>
    `;
    
    document.body.appendChild(modal);
    
    // Close on click outside or close button
    modal.addEventListener('click', (e) => {
        if (e.target === modal) {
            modal.remove();
        }
    });
    
    // Add keyboard support (ESC to close)
    const closeModal = (e) => {
        if (e.key === 'Escape') {
            modal.remove();
            document.removeEventListener('keydown', closeModal);
        }
    };
    document.addEventListener('keydown', closeModal);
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
        const score = item.score !== 'base' ? ((item.enhanced_score || item.score) * 100).toFixed(1) + '%' : 'Base';
        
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
    
    // Update model stats with enhanced information
    updateModelStatsDisplay();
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
    
    // Clean up progress interval
    if (overlay.progressInterval) {
        clearInterval(overlay.progressInterval);
        delete overlay.progressInterval;
    }
    
    overlay.classList.add('hidden');
}

// Progressive loading with detailed steps
function showProgressiveLoading(mainMessage, steps) {
    const overlay = document.getElementById('loadingOverlay');
    const text = document.getElementById('loadingText');
    
    text.innerHTML = `
        <div class="text-center">
            <div class="text-lg font-semibold mb-4">${mainMessage}</div>
            <div class="space-y-2" id="progressSteps">
                ${steps.map((step, i) => `
                    <div class="flex items-center text-sm text-gray-300" id="step-${i}">
                        <div class="w-4 h-4 mr-3 border-2 border-gray-400 rounded-full" id="step-${i}-indicator"></div>
                        ${step}
                    </div>
                `).join('')}
            </div>
            <div class="mt-4">
                <div class="bg-gray-700 rounded-full h-2">
                    <div class="bg-gradient-to-r from-blue-500 to-purple-500 h-2 rounded-full transition-all duration-300" 
                         id="progressBar" style="width: 0%"></div>
                </div>
                <div class="text-xs text-gray-400 mt-2" id="progressText">Initializing...</div>
            </div>
        </div>
    `;
    
    overlay.classList.remove('hidden');
    
    // Simulate progress steps
    let currentStep = 0;
    const totalSteps = steps.length;
    
    const progressInterval = setInterval(() => {
        if (currentStep < totalSteps) {
            // Mark current step as active
            const indicator = document.getElementById(`step-${currentStep}-indicator`);
            if (indicator) {
                indicator.classList.remove('border-gray-400');
                indicator.classList.add('bg-blue-500', 'border-blue-500');
                indicator.innerHTML = '<div class="w-2 h-2 bg-white rounded-full m-0.5"></div>';
            }
            
            // Update progress bar
            const progress = ((currentStep + 1) / totalSteps) * 100;
            const progressBar = document.getElementById('progressBar');
            const progressText = document.getElementById('progressText');
            
            if (progressBar) progressBar.style.width = `${progress}%`;
            if (progressText) progressText.textContent = `Step ${currentStep + 1} of ${totalSteps}`;
            
            currentStep++;
        } else {
            clearInterval(progressInterval);
        }
    }, 800); // Update every 800ms
    
    // Store interval for cleanup
    overlay.progressInterval = progressInterval;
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

// Load available models from backend
async function loadAvailableModels() {
    try {
        const response = await fetch('/models');
        const result = await response.json();
        
        if (response.ok) {
            availableModels = result;
            updateModelDimensionOptions();
            updateModelStatsDisplay();
        }
    } catch (error) {
        console.error('Failed to load available models:', error);
    }
}

// Update model dimension options in the create index form
function updateModelDimensionOptions() {
    const dropdown = document.getElementById('newIndexDimension');
    if (!dropdown || !availableModels.dimension_groups) return;
    
    dropdown.innerHTML = '';
    
    // Group models by dimension and create options
    for (const dimension of availableModels.available_dimensions) {
        const models = availableModels.dimension_groups[dimension];
        const modelTypes = [...new Set(models.map(m => m.type))];
        const descriptions = models.map(m => m.description).join(' / ');
        
        const option = document.createElement('option');
        option.value = dimension;
        option.textContent = `${dimension}D - ${descriptions}`;
        
        // Select 768D as default (most common)
        if (dimension === 768) {
            option.selected = true;
        }
        
        dropdown.appendChild(option);
    }
}

// Update model stats display with current model info
function updateModelStatsDisplay() {
    const modelStats = document.getElementById('modelStats');
    if (!modelStats || !systemStats) return;
    
    const currentModels = systemStats.quality_improvements?.models_used || ['Unknown'];
    const featureDim = systemStats.quality_improvements?.feature_dimension || systemStats.feature_dimension || 'Unknown';
    
    modelStats.innerHTML = `
        <div class="flex justify-between"><span>Current models:</span><span class="font-medium text-xs">${currentModels.join(', ')}</span></div>
        <div class="flex justify-between"><span>Feature dimension:</span><span class="font-medium">${featureDim}</span></div>
        <div class="flex justify-between"><span>Device:</span><span class="font-medium">${systemStats.device || 'Unknown'}</span></div>
        <div class="flex justify-between"><span>Available models:</span><span class="font-medium">${availableModels.total_models || 0}</span></div>
    `;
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

// ================================
// INDEX MANAGEMENT FUNCTIONALITY
// ================================

// Initialize index management
function initializeIndexManagement() {
    const indexSelector = document.getElementById('indexSelector');
    const switchIndexBtn = document.getElementById('switchIndexBtn');
    const refreshIndexesBtn = document.getElementById('refreshIndexesBtn');
    const createIndexBtn = document.getElementById('createIndexBtn');
    
    if (indexSelector) {
        indexSelector.addEventListener('click', showIndexSelectorDropdown);
    }
    
    if (switchIndexBtn) {
        switchIndexBtn.addEventListener('click', switchToSelectedIndex);
    }
    
    if (refreshIndexesBtn) {
        refreshIndexesBtn.addEventListener('click', () => {
            loadAvailableIndexes(true);
        });
    }
    
    if (createIndexBtn) {
        createIndexBtn.addEventListener('click', createNewIndex);
    }
    
    // Initialize model selection event handlers
    initializeModelSelection();
    
    // Add real-time model config preview
    const newIndexNameInput = document.getElementById('newIndexName');
    if (newIndexNameInput) {
        newIndexNameInput.addEventListener('input', previewModelConfigForIndex);
    }
}

// Show index selector dropdown (for header)
function showIndexSelectorDropdown() {
    if (availableIndexes.length === 0) {
        showToast('Loading indexes...', 'info');
        loadAvailableIndexes();
        return;
    }
    
    const options = availableIndexes.map(idx => {
        const modelInfo = idx.model_summary ? ` • ${idx.model_summary}` : '';
        return `<option value="${idx.name}" ${idx.is_current ? 'selected' : ''}>${idx.name} (${idx.document_count} docs, ${idx.feature_dimension}D${modelInfo})</option>`;
    }).join('');
    
    const dropdown = document.createElement('select');
    dropdown.className = 'absolute top-full left-0 right-0 mt-1 bg-white border border-gray-300 rounded-lg shadow-lg z-50';
    dropdown.innerHTML = options;
    dropdown.style.maxHeight = '200px';
    dropdown.style.overflowY = 'auto';
    
    dropdown.addEventListener('change', function() {
        if (this.value) {
            switchIndex(this.value);
        }
        this.remove();
    });
    
    const selector = document.getElementById('indexSelector');
    selector.style.position = 'relative';
    selector.appendChild(dropdown);
    dropdown.focus();
    
    // Remove dropdown when clicking outside
    setTimeout(() => {
        document.addEventListener('click', function removeDropdown(e) {
            if (!selector.contains(e.target)) {
                dropdown.remove();
                document.removeEventListener('click', removeDropdown);
            }
        });
    }, 100);
}

// Load available indexes
async function loadAvailableIndexes(showMessage = false) {
    try {
        if (showMessage) showLoading('Loading indexes...');
        
        const response = await fetch('/indexes');
        const result = await response.json();
        
        if (response.ok) {
            availableIndexes = result.indexes || [];
            currentIndexData = availableIndexes.find(idx => idx.is_current) || null;
            
            updateIndexDisplays();
            updateIndexDropdown();
            updateAllIndexesList();
            
            if (showMessage) {
                showToast(`Loaded ${availableIndexes.length} indexes`, 'success');
            }
        } else {
            throw new Error(result.detail || 'Failed to load indexes');
        }
    } catch (error) {
        console.error('Error loading indexes:', error);
        if (showMessage) {
            showToast('Failed to load indexes: ' + error.message, 'error');
        }
    } finally {
        if (showMessage) hideLoading();
    }
}

// Preview model configuration for index name
async function previewModelConfigForIndex() {
    const nameInput = document.getElementById('newIndexName');
    const indexName = nameInput?.value.trim();
    
    // Clear preview if no name
    if (!indexName) {
        clearModelConfigPreview();
        return;
    }
    
    try {
        const response = await fetch(`/models/preview?index_name=${encodeURIComponent(indexName)}`);
        const preview = await response.json();
        
        if (response.ok) {
            displayModelConfigPreview(preview);
        } else {
            clearModelConfigPreview();
        }
    } catch (error) {
        console.error('Error previewing model config:', error);
        clearModelConfigPreview();
    }
}

// Display model configuration preview
function displayModelConfigPreview(preview) {
    let previewContainer = document.getElementById('modelConfigPreview');
    
    // Create preview container if it doesn't exist
    if (!previewContainer) {
        previewContainer = document.createElement('div');
        previewContainer.id = 'modelConfigPreview';
        previewContainer.className = 'mt-3 p-3 bg-blue-50 border border-blue-200 rounded-lg';
        
        // Insert after the index name input
        const nameInput = document.getElementById('newIndexName');
        if (nameInput && nameInput.parentNode) {
            nameInput.parentNode.appendChild(previewContainer);
        }
    }
    
    // Build preview content
    const modelList = preview.model_details.map(model => 
        `<span class="inline-block bg-blue-100 text-blue-800 px-2 py-1 rounded text-xs mr-1 mb-1">
            ${model.key} (${model.feature_dim}D)
        </span>`
    ).join('');
    
    previewContainer.innerHTML = `
        <div class="text-sm">
            <div class="font-medium text-blue-800 mb-2">
                <i class="fas fa-preview mr-1"></i>
                Model Configuration Preview
            </div>
            <div class="mb-2">
                <strong>Models:</strong> ${modelList}
            </div>
            <div class="grid grid-cols-2 gap-2 text-xs text-blue-700">
                <div><strong>Total Dimension:</strong> ${preview.total_dimension}D</div>
                <div><strong>Fusion:</strong> ${preview.fusion_method}</div>
            </div>
            <div class="mt-2 text-xs text-blue-600 italic">
                ${preview.recommendation}
            </div>
        </div>
    `;
}

// Clear model configuration preview
function clearModelConfigPreview() {
    const previewContainer = document.getElementById('modelConfigPreview');
    if (previewContainer) {
        previewContainer.remove();
    }
}

// Update index displays
function updateIndexDisplays() {
    const currentIndexElement = document.getElementById('currentIndex');
    if (currentIndexElement) {
        if (currentIndexData) {
            currentIndexElement.textContent = currentIndexData.name;
            currentIndexElement.title = `${currentIndexData.document_count} documents, ${currentIndexData.size}`;
        } else {
            currentIndexElement.textContent = 'None';
            currentIndexElement.title = 'No index selected';
        }
    }
}

// Update index dropdown in the indexes tab
function updateIndexDropdown() {
    const dropdown = document.getElementById('indexDropdown');
    if (dropdown) {
        dropdown.innerHTML = '';
        
        if (availableIndexes.length === 0) {
            dropdown.innerHTML = '<option value="">No indexes available</option>';
            return;
        }
        
        dropdown.innerHTML = '<option value="">Select an index...</option>';
        availableIndexes.forEach(idx => {
            const option = document.createElement('option');
            option.value = idx.name;
            
            // Include model information in dropdown text
            let modelInfo = '';
            if (idx.model_summary) {
                modelInfo = ` • ${idx.model_summary}`;
            }
            
            option.textContent = `${idx.name} (${idx.document_count} docs, ${idx.feature_dimension}D${modelInfo})`;
            option.title = `Model Configuration: ${idx.model_summary || 'Unknown'} | ${idx.fusion_method === 'ensemble' ? 'Multi-model ensemble' : 'Single model'}`;
            
            if (idx.is_current) {
                option.selected = true;
                dropdown.insertBefore(option, dropdown.firstChild);
            } else {
                dropdown.appendChild(option);
            }
        });
    }
}

// Update all indexes list
function updateAllIndexesList() {
    const listElement = document.getElementById('allIndexesList');
    if (!listElement) return;
    
    if (availableIndexes.length === 0) {
        listElement.innerHTML = '<div class="text-center text-gray-500 py-4">No indexes found</div>';
        return;
    }
    
    listElement.innerHTML = '';
    
    availableIndexes.forEach(idx => {
        const indexItem = document.createElement('div');
        indexItem.className = `border rounded-lg p-4 ${idx.is_current ? 'border-primary bg-blue-50' : 'border-gray-200'}`;
        
        const healthColor = idx.health === 'green' ? 'text-green-500' : 
                           idx.health === 'yellow' ? 'text-yellow-500' : 'text-red-500';
        
        // Build model configuration display
        let modelConfigHtml = '';
        if (idx.model_configs && idx.model_details) {
            const modelTags = idx.model_details.map(model => 
                `<span class="inline-block bg-gray-100 text-gray-700 px-2 py-1 rounded text-xs mr-1 mb-1">
                    ${model.key} (${model.feature_dim}D)
                </span>`
            ).join('');
            
            modelConfigHtml = `
                <div class="mt-3 pt-3 border-t border-gray-200">
                    <div class="text-sm text-gray-600 mb-2">
                        <i class="fas fa-cogs mr-1"></i>
                        Model Configuration:
                    </div>
                    <div class="flex flex-wrap gap-1">
                        ${modelTags}
                    </div>
                    <div class="text-xs text-gray-500 mt-1">
                        ${idx.fusion_method === 'ensemble' ? 'Multi-model ensemble' : 'Single model'} • ${idx.model_summary}
                    </div>
                </div>
            `;
        }
        
        indexItem.innerHTML = `
            <div class="flex items-center justify-between mb-2">
                <h4 class="font-medium text-gray-800 flex items-center gap-2">
                    <i class="fas fa-database text-primary"></i>
                    ${idx.name}
                    ${idx.is_current ? '<span class="bg-primary text-white px-2 py-1 rounded-full text-xs">CURRENT</span>' : ''}
                </h4>
                <div class="flex items-center gap-1">
                    <i class="fas fa-circle ${healthColor}"></i>
                    <span class="text-sm text-gray-600">${idx.health}</span>
                </div>
            </div>
            <div class="grid grid-cols-3 gap-4 text-sm">
                <div>
                    <span class="text-gray-600">Documents:</span>
                    <span class="font-medium">${idx.document_count.toLocaleString()}</span>
                </div>
                <div>
                    <span class="text-gray-600">Size:</span>
                    <span class="font-medium">${idx.size}</span>
                </div>
                <div>
                    <span class="text-gray-600">Features:</span>
                    <span class="font-medium">${idx.feature_dimension}D</span>
                </div>
            </div>
            ${modelConfigHtml}
            <div class="mt-3 flex gap-2">
                ${!idx.is_current ? `
                    <button onclick="switchIndex('${idx.name}')" class="bg-primary text-white px-3 py-1 rounded text-sm hover:bg-primary/80 transition-colors flex items-center gap-1">
                        <i class="fas fa-exchange-alt"></i>
                        Switch to this index
                    </button>
                ` : ''}
                <button onclick="deleteIndex('${idx.name}')" class="bg-red-500 text-white px-3 py-1 rounded text-sm hover:bg-red-600 transition-colors flex items-center gap-1">
                    <i class="fas fa-trash"></i>
                    Delete
                </button>
            </div>
        `;
        
        listElement.appendChild(indexItem);
    });
}

// Load current index information
async function loadCurrentIndexInfo() {
    try {
        const response = await fetch('/indexes/info');
        const info = await response.json();
        
        if (response.ok) {
            updateCurrentIndexInfo(info);
        }
    } catch (error) {
        console.error('Error loading current index info:', error);
    }
}

// Update current index info display
function updateCurrentIndexInfo(info) {
    const nameElement = document.getElementById('currentIndexName');
    const docsElement = document.getElementById('currentIndexDocs');
    const dimElement = document.getElementById('currentIndexDim');
    const sizeElement = document.getElementById('currentIndexSize');
    const modelsElement = document.getElementById('currentIndexModels');
    
    if (info && info.exists) {
        if (nameElement) nameElement.textContent = info.name || 'Unknown';
        if (docsElement) docsElement.textContent = (info.document_count || 0).toLocaleString();
        if (dimElement) {
            const features = info.mapping?.properties?.features;
            const dimension = features?.dims || 'Unknown';
            dimElement.textContent = dimension + 'D';
        }
        if (sizeElement) sizeElement.textContent = formatBytes(info.size_in_bytes || 0);
        
        // Update model configuration info
        if (modelsElement) {
            const currentIndex = availableIndexes.find(idx => idx.is_current);
            if (currentIndex && currentIndex.model_details) {
                const modelTags = currentIndex.model_details.map(model => 
                    `<span class="inline-block bg-blue-100 text-blue-800 px-2 py-1 rounded text-xs mr-1 mb-1">
                        ${model.key} (${model.feature_dim}D)
                    </span>`
                ).join('');
                
                modelsElement.innerHTML = `
                    <div class="flex flex-wrap gap-1 mb-1">
                        ${modelTags}
                    </div>
                    <div class="text-xs text-gray-500">
                        ${currentIndex.fusion_method === 'ensemble' ? 'Multi-model ensemble' : 'Single model'}
                    </div>
                `;
            } else {
                modelsElement.textContent = 'Model info not available';
            }
        }
    } else {
        if (nameElement) nameElement.textContent = 'No index selected';
        if (docsElement) docsElement.textContent = '0';
        if (dimElement) dimElement.textContent = '-';
        if (sizeElement) sizeElement.textContent = '0 Bytes';
        if (modelsElement) modelsElement.textContent = '-';
    }
}

// Switch to selected index (from dropdown)
async function switchToSelectedIndex() {
    const dropdown = document.getElementById('indexDropdown');
    const selectedIndex = dropdown?.value;
    
    if (!selectedIndex) {
        showToast('Please select an index to switch to', 'warning');
        return;
    }
    
    await switchIndex(selectedIndex);
}

// Switch to specified index
async function switchIndex(indexName) {
    if (!indexName) return;
    
    showLoading(`Switching to index: ${indexName}...`);
    
    try {
        const formData = new FormData();
        formData.append('index_name', indexName);
        
        const response = await fetch('/indexes/switch', {
            method: 'POST',
            body: formData
        });
        
        const result = await response.json();
        
        if (response.ok) {
            showToast(`Successfully switched to: ${indexName}`, 'success');
            
            // Reload all data
            await loadAvailableIndexes();
            await loadCurrentIndexInfo();
            await loadSystemStats();
            
        } else {
            throw new Error(result.detail || 'Failed to switch index');
        }
    } catch (error) {
        console.error('Error switching index:', error);
        showToast('Failed to switch index: ' + error.message, 'error');
    } finally {
        hideLoading();
    }
}

// Create new index
async function createNewIndex() {
    const nameElement = document.getElementById('newIndexName');
    const descriptionElement = document.getElementById('newIndexDescription');
    
    const name = nameElement?.value.trim();
    const description = descriptionElement?.value.trim();
    
    if (!name) {
        showToast('Please enter an index name', 'warning');
        nameElement?.focus();
        return;
    }
    
    // Validate index name
    if (!/^[a-z][a-z0-9_]*$/.test(name)) {
        showToast('Index name must start with a letter and contain only lowercase letters, numbers, and underscores', 'warning');
        nameElement?.focus();
        return;
    }
    
    // Check if index already exists
    if (availableIndexes.some(idx => idx.name === name)) {
        showToast('An index with this name already exists', 'warning');
        nameElement?.focus();
        return;
    }
    
    // Get selected models
    const selectedModels = getSelectedModels();
    if (!selectedModels || selectedModels.length === 0) {
        showToast('Please select at least one model', 'warning');
        return;
    }
    
    showLoading(`Creating index: ${name}...`);
    
    try {
        const formData = new FormData();
        formData.append('index_name', name);
        formData.append('model_configs', JSON.stringify(selectedModels));
        if (description) {
            formData.append('description', description);
        }
        
        const response = await fetch('/indexes/create', {
            method: 'POST',
            body: formData
        });
        
        const result = await response.json();
        
        if (response.ok) {
            showToast(`Successfully created index: ${name} with ${selectedModels.join(', ')}`, 'success');
            
            // Clear form
            if (nameElement) nameElement.value = '';
            if (descriptionElement) descriptionElement.value = '';
            resetModelSelection();
            
            // Reload indexes
            await loadAvailableIndexes();
            
        } else {
            throw new Error(result.detail || 'Failed to create index');
        }
    } catch (error) {
        console.error('Error creating index:', error);
        showToast('Failed to create index: ' + error.message, 'error');
    } finally {
        hideLoading();
    }
}

// Get selected models from the create index form
function getSelectedModels() {
    const singleMode = document.getElementById('singleModelMode')?.checked;
    const multiMode = document.getElementById('multiModelMode')?.checked;
    
    if (singleMode) {
        const selectedModel = document.getElementById('singleModelSelect')?.value;
        return selectedModel ? [selectedModel] : [];
    } else if (multiMode) {
        const checkboxes = document.querySelectorAll('.model-checkbox:checked');
        return Array.from(checkboxes).map(cb => cb.value);
    }
    
    return [];
}

// Delete an index with confirmation
async function deleteIndex(indexName) {
    // Show confirmation dialog
    const confirmed = confirm(
        `⚠️ Are you sure you want to delete the index "${indexName}"?\n\n` +
        `This action cannot be undone and will permanently remove:\n` +
        `• All indexed images and embeddings\n` +
        `• All search history for this index\n` +
        `• All associated metadata\n\n` +
        `Click OK to proceed with deletion.`
    );
    
    if (!confirmed) {
        return;
    }
    
    // Additional confirmation by typing DELETE
    const confirmText = prompt(
        `Please type "DELETE" to confirm deletion of index "${indexName}":`,
        ""
    );
    
    if (confirmText !== "DELETE") {
        showToast('Deletion cancelled - confirmation text did not match', 'warning');
        return;
    }
    
    showLoading(`Deleting index: ${indexName}...`);
    
    try {
        const response = await fetch(`/indexes/${encodeURIComponent(indexName)}?confirm=true`, {
            method: 'DELETE',
        });
        
        const result = await response.json();
        
        if (response.ok) {
            showToast(`Successfully deleted index: ${indexName}`, 'success');
            
            // Reload indexes to reflect the deletion
            await loadAvailableIndexes();
            
            // If we deleted the current index, reload current index info
            if (currentIndex === indexName) {
                await loadCurrentIndexInfo();
            }
            
        } else {
            throw new Error(result.detail || 'Failed to delete index');
        }
    } catch (error) {
        console.error('Error deleting index:', error);
        showToast('Failed to delete index: ' + error.message, 'error');
    } finally {
        hideLoading();
    }
}

// Reset model selection form
function resetModelSelection() {
    // Reset to single model mode
    const singleMode = document.getElementById('singleModelMode');
    if (singleMode) singleMode.checked = true;
    
    // Reset single model select to default
    const singleSelect = document.getElementById('singleModelSelect');
    if (singleSelect) singleSelect.value = 'dinov2-base';
    
    // Uncheck all multi-model checkboxes
    document.querySelectorAll('.model-checkbox').forEach(cb => cb.checked = false);
    
    // Update UI
    updateModelSelectionUI();
    updateSelectedModelInfo();
}

// Update model selection UI based on mode
function updateModelSelectionUI() {
    const singleMode = document.getElementById('singleModelMode')?.checked;
    const multiMode = document.getElementById('multiModelMode')?.checked;
    const multiOptions = document.getElementById('multiModelOptions');
    const singleSelect = document.getElementById('singleModelSelect');
    
    if (singleMode) {
        // Enable single model select
        if (singleSelect) singleSelect.disabled = false;
        // Disable multi-model options
        if (multiOptions) {
            multiOptions.classList.add('opacity-50');
            multiOptions.querySelectorAll('.model-checkbox').forEach(cb => cb.disabled = true);
        }
    } else if (multiMode) {
        // Disable single model select
        if (singleSelect) singleSelect.disabled = true;
        // Enable multi-model options
        if (multiOptions) {
            multiOptions.classList.remove('opacity-50');
            multiOptions.querySelectorAll('.model-checkbox').forEach(cb => cb.disabled = false);
        }
    }
}

// Update selected model information display
function updateSelectedModelInfo() {
    const selectedModels = getSelectedModels();
    const infoText = document.getElementById('selectedModelText');
    const infoDesc = document.getElementById('selectedModelDescription');
    
    if (!infoText || !infoDesc) return;
    
    const modelDescriptions = {
        'dinov2-base': { name: 'DINOv2 Base (768D)', desc: 'Balanced performance suitable for most use cases' },
        'dinov2-large': { name: 'DINOv2 Large (1024D)', desc: 'High quality features for demanding applications' },
        'dinov2-giant': { name: 'DINOv2 Giant (1536D)', desc: 'Maximum quality, highest accuracy' },
        'clip-base': { name: 'CLIP Base (768D)', desc: 'Text-image understanding and cross-modal similarity' },
        'siglip-so400m': { name: 'SigLIP SO400M (1152D)', desc: 'Fine-grained similarity detection and localization' },
        'eva02-large': { name: 'EVA-02 Large (1024D)', desc: 'Advanced vision transformer for high-quality features' }
    };
    
    if (selectedModels.length === 0) {
        infoText.textContent = 'No models selected';
        infoDesc.textContent = 'Please select at least one model';
    } else if (selectedModels.length === 1) {
        const model = modelDescriptions[selectedModels[0]];
        infoText.textContent = model ? model.name : selectedModels[0];
        infoDesc.textContent = model ? model.desc : 'Single model configuration';
    } else {
        const modelNames = selectedModels.map(m => modelDescriptions[m]?.name || m).join(' + ');
        infoText.textContent = `${modelNames} (Ensemble)`;
        infoDesc.textContent = `Multi-model ensemble with ${selectedModels.length} models for enhanced accuracy`;
    }
}

// Initialize model selection event handlers
function initializeModelSelection() {
    // Radio button event handlers
    const singleModeRadio = document.getElementById('singleModelMode');
    const multiModeRadio = document.getElementById('multiModelMode');
    
    if (singleModeRadio) {
        singleModeRadio.addEventListener('change', () => {
            updateModelSelectionUI();
            updateSelectedModelInfo();
        });
    }
    
    if (multiModeRadio) {
        multiModeRadio.addEventListener('change', () => {
            updateModelSelectionUI();
            updateSelectedModelInfo();
        });
    }
    
    // Single model select change handler
    const singleModelSelect = document.getElementById('singleModelSelect');
    if (singleModelSelect) {
        singleModelSelect.addEventListener('change', updateSelectedModelInfo);
    }
    
    // Multi-model checkbox handlers
    document.querySelectorAll('.model-checkbox').forEach(checkbox => {
        checkbox.addEventListener('change', updateSelectedModelInfo);
    });
    
    // Initialize UI state
    updateModelSelectionUI();
    updateSelectedModelInfo();
}