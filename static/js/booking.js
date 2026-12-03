// MediConnect Slot Booking and Smart Suggestions Interactivity
document.addEventListener('DOMContentLoaded', () => {
  // Slot selection on doctor profile & booking page
  const slotElements = document.querySelectorAll('.slot-item.available');
  const timeInput = document.getElementById('appointment_time');
  const dateInput = document.getElementById('appointment_date');
  const selectedSlotDisplay = document.getElementById('selected_slot_display');

  slotElements.forEach(slot => {
    slot.addEventListener('click', () => {
      // Remove selected from others
      slotElements.forEach(s => s.classList.remove('selected'));
      // Mark clicked as selected
      slot.classList.add('selected');

      const chosenTime = slot.dataset.time;
      if (timeInput) {
        timeInput.value = chosenTime;
      }
      if (selectedSlotDisplay) {
        selectedSlotDisplay.textContent = chosenTime;
      }
    });
  });

  // Smart suggestion pills handler
  const suggestionPills = document.querySelectorAll('.suggestion-pill');
  suggestionPills.forEach(pill => {
    pill.addEventListener('click', () => {
      const sugDate = pill.dataset.date;
      const sugTime = pill.dataset.time;

      if (dateInput) {
        dateInput.value = sugDate;
      }
      if (timeInput) {
        timeInput.value = sugTime;
      }
      if (selectedSlotDisplay) {
        selectedSlotDisplay.textContent = `${sugDate} at ${sugTime}`;
      }

      // Visual highlight
      suggestionPills.forEach(p => p.style.borderColor = '#22c55e');
      pill.style.background = '#22c55e';
      pill.style.color = '#ffffff';
    });
  });
});
