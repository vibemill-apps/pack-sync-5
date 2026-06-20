// Service Worker registration
if ('serviceWorker' in navigator) {
    window.addEventListener('load', () => {
        navigator.serviceWorker.register('/static/sw.js')
            .then(reg => console.log('SW registered'))
            .catch(err => console.log('SW registration failed', err));
    });
}

// Only run on trip page
if (typeof TRIP_ID !== 'undefined') {
    const itemList = document.getElementById('item-list');
    const addBtn = document.getElementById('add-item-btn');
    const itemNameInput = document.getElementById('item-name');
    const itemCategorySelect = document.getElementById('item-category');

    // Poll every 3 seconds
    let pollInterval = setInterval(loadItems, 3000);

    function loadItems() {
        fetch(`/api/trips/${TRIP_ID}/items`)
            .then(res => res.json())
            .then(items => {
                renderItems(items);
            });
    }

    function renderItems(items) {
        itemList.innerHTML = '';
        items.forEach(item => {
            const div = document.createElement('div');
            div.className = 'item' + (item.checked ? ' checked' : '');
            div.dataset.id = item.id;
            div.innerHTML = `
                <span class="category">${getEmoji(item.category)}</span>
                <span class="name">${item.name}</span>
                <span class="added-by">${item.added_by}</span>
                <div class="actions">
                    <button class="toggle-btn" data-id="${item.id}">${item.checked ? '☑️' : '⬜'}</button>
                    <button class="delete-btn" data-id="${item.id}">🗑️</button>
                </div>
            `;
            itemList.appendChild(div);
        });

        // Attach event listeners
        document.querySelectorAll('.toggle-btn').forEach(btn => {
            btn.addEventListener('click', function() {
                const id = this.dataset.id;
                fetch(`/api/items/${id}/toggle`, { method: 'PUT' })
                    .then(res => res.json())
                    .then(data => {
                        // Update UI immediately
                        const itemDiv = this.closest('.item');
                        itemDiv.classList.toggle('checked');
                        this.textContent = data.checked ? '☑️' : '⬜';
                    });
            });
        });

        document.querySelectorAll('.delete-btn').forEach(btn => {
            btn.addEventListener('click', function() {
                const id = this.dataset.id;
                if (confirm('Delete this item?')) {
                    fetch(`/api/items/${id}`, { method: 'DELETE' })
                        .then(res => res.json())
                        .then(data => {
                            if (data.success) {
                                this.closest('.item').remove();
                            }
                        });
                }
            });
        });
    }

    function getEmoji(category) {
        const map = {
            'Backpack': '🎒',
            'Clothing': '👕',
            'Food': '🍴',
            'Toiletries': '🧴',
            'Electronics': '📱',
            'Entertainment': '🎮',
            'Tools': '🧰',
            'First Aid': '🩹',
            'Other': '📦'
        };
        return map[category] || '📦';
    }

    addBtn.addEventListener('click', function() {
        const name = itemNameInput.value.trim();
        const category = itemCategorySelect.value;
        if (!name) return;
        fetch('/api/items', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ trip_id: TRIP_ID, name, category })
        })
        .then(res => res.json())
        .then(item => {
            itemNameInput.value = '';
            loadItems(); // refresh
        });
    });

    // Borrow buttons
    document.querySelectorAll('.borrow-btn').forEach(btn => {
        btn.addEventListener('click', function() {
            const itemId = this.dataset.itemId;
            const tripId = this.dataset.tripId;
            fetch('/api/borrow', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ trip_id: tripId, item_id: itemId })
            })
            .then(res => res.json())
            .then(item => {
                loadItems();
                this.closest('li').remove(); // remove from inventory list (or just reload)
            });
        });
    });

    // Initial load
    loadItems();
}