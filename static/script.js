function toggleDateFields() {
    const period = document.getElementById('period').value;
    const dailyGroup = document.getElementById('daily-group');
    const monthlyGroup = document.getElementById('monthly-group');
    const yearlyGroup = document.getElementById('yearly-group');
    const customGroup = document.getElementById('custom-group');

    // Hide all by default
    dailyGroup.style.display = 'none';
    monthlyGroup.style.display = 'none';
    yearlyGroup.style.display = 'none';
    customGroup.style.display = 'none';

    if (period === 'daily') {
        dailyGroup.style.display = 'block';
    } else if (period === 'monthly') {
        monthlyGroup.style.display = 'block';
    } else if (period === 'yearly') {
        yearlyGroup.style.display = 'block';
    } else if (period === 'custom') {
        customGroup.style.display = 'block';
    }
}

// Run on page load
document.addEventListener('DOMContentLoaded', function() {
    if (document.getElementById('period')) {
        toggleDateFields();
    }
});
