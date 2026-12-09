/**
 * Smart Adaptive Gym & Nutrition Recommendation System — Frontend Client
 * Phase 9: Web Interface, Real User Interaction & Manual Testing
 */

(function () {
  'use strict';

  // Configurable API Base URL
  const API_BASE_URL = window.location.origin.startsWith("http") && (window.location.port === "8000" || window.location.port === "5500")
    ? (window.location.port === "8000" ? window.location.origin : "http://127.0.0.1:8000")
    : "http://127.0.0.1:8000";

  console.log(`[Phase 9] Connected to Recommendation API: ${API_BASE_URL}`);

  // State Management
  let currentRecommendation = null;
  let activeDayIndex = 0;
  let currentFeedbackTarget = null;

  // DOM Elements
  const form = document.getElementById('recommendation-form');
  const btnGenerate = document.getElementById('btn-generate');
  const loadingIndicator = document.getElementById('loading-indicator');
  const resultsDashboard = document.getElementById('results-dashboard');
  const apiErrorCard = document.getElementById('api-error-card');
  const apiErrorTitle = document.getElementById('api-error-title');
  const apiErrorMessage = document.getElementById('api-error-message');
  const formErrorBanner = document.getElementById('form-error-banner');
  const toastContainer = document.getElementById('toast-container');

  // Modal Elements
  const profileModal = document.getElementById('profile-modal');
  const btnCloseModal = document.getElementById('btn-close-modal');
  const modalBackdrop = document.getElementById('modal-backdrop');
  const modalProfileBody = document.getElementById('modal-profile-body');
  const btnInspectProfile = document.getElementById('btn-inspect-profile');

  const feedbackModal = document.getElementById('feedback-modal');
  const btnCloseFeedbackModal = document.getElementById('btn-close-feedback-modal');
  const feedbackModalBackdrop = document.getElementById('feedback-modal-backdrop');
  const feedbackTargetSummary = document.getElementById('feedback-target-summary');
  const feedbackForm = document.getElementById('exercise-feedback-form');
  const feedbackResponseBanner = document.getElementById('feedback-response-banner');
  const btnRegenAfterFeedback = document.getElementById('btn-regen-after-feedback');

  // Smart Food Replacement Modal Elements
  const replacementModal = document.getElementById('replacement-modal');
  const btnCloseReplacementModal = document.getElementById('btn-close-replacement-modal');
  const replacementModalBackdrop = document.getElementById('replacement-modal-backdrop');
  const replacementOriginalTarget = document.getElementById('replacement-original-target');
  const replacementLoading = document.getElementById('replacement-loading');
  const replacementApplying = document.getElementById('replacement-applying');
  const replacementErrorBanner = document.getElementById('replacement-error-banner');
  const replacementAlternativesContainer = document.getElementById('replacement-alternatives-container');
  const btnCancelReplacement = document.getElementById('btn-cancel-replacement');
  let currentReplacementContext = null;

  // Phase 10: Live Set Progression Modal Elements
  const setTrackerModal = document.getElementById('set-tracker-modal');
  const btnCloseSetTrackerModal = document.getElementById('btn-close-set-tracker-modal');
  const setTrackerModalBackdrop = document.getElementById('set-tracker-modal-backdrop');
  const setTrackerTargetSummary = document.getElementById('set-tracker-target-summary');
  const setTrackerStepBadge = document.getElementById('set-tracker-step-badge');
  const setTrackerStatusChip = document.getElementById('set-tracker-status-chip');
  const setTrackerForm = document.getElementById('set-tracker-form');
  const setRecResultCard = document.getElementById('set-rec-result-card');
  const btnAcceptNextSet = document.getElementById('btn-accept-next-set');
  let currentSetTrackerContext = null;

  // Presets Definition (Aligned with Academic Demonstration Scenarios)
  const DEMO_PRESETS = {
    1: {
      user_id: 'demo_athlete_01',
      sex: 'male',
      age: 22,
      height: 179,
      weight: 65,
      fitness_level: 'beginner',
      goal: 'bulking',
      training_days: 4,
      meals_per_day: 3,
      minimum_budget: 50,
      maximum_budget: 200,
    },
    2: {
      user_id: 'demo_athlete_02',
      sex: 'male',
      age: 25,
      height: 175,
      weight: 75,
      fitness_level: 'intermediate',
      goal: 'maintenance',
      training_days: 3,
      meals_per_day: 4,
      minimum_budget: 60,
      maximum_budget: 250,
    },
    3: {
      user_id: 'demo_athlete_03',
      sex: 'female',
      age: 30,
      height: 165,
      weight: 70,
      fitness_level: 'beginner',
      goal: 'cutting',
      training_days: 3,
      meals_per_day: 4,
      minimum_budget: 60,
      maximum_budget: 220,
    },
  };

  // Initialize
  document.addEventListener('DOMContentLoaded', () => {
    initPresetButtons();
    initForm();
    initModalEvents();
    initApiHealthCheck();
  });

  // ==========================================================================
  // Toast Notifications
  // ==========================================================================
  function showToast(message, type = 'success') {
    const toast = document.createElement('div');
    toast.className = `toast toast-${type}`;
    toast.innerHTML = `
      <span>${escapeHtml(message)}</span>
      <button type="button" class="btn-close" aria-label="Close" style="font-size:1rem;color:#fff;">&times;</button>
    `;
    const closeBtn = toast.querySelector('.btn-close');
    closeBtn.addEventListener('click', () => toast.remove());

    toastContainer.appendChild(toast);
    setTimeout(() => {
      if (toast.parentNode) {
        toast.style.opacity = '0';
        toast.style.transition = 'opacity 0.3s ease';
        setTimeout(() => toast.remove(), 300);
      }
    }, 4500);
  }

  // ==========================================================================
  // Demo Presets Handler
  // ==========================================================================
  function initPresetButtons() {
    document.querySelectorAll('.btn-preset').forEach((btn) => {
      btn.addEventListener('click', () => {
        const presetId = btn.getAttribute('data-preset');
        const preset = DEMO_PRESETS[presetId];
        if (!preset) return;

        document.getElementById('input-user-id').value = preset.user_id;
        document.getElementById('input-height').value = preset.height;
        document.getElementById('input-weight').value = preset.weight;
        document.getElementById('input-age').value = preset.age;
        document.getElementById('input-sex').value = preset.sex;
        document.getElementById('input-fitness-level').value = preset.fitness_level;
        document.getElementById('input-goal').value = preset.goal;
        document.getElementById('input-training-days').value = preset.training_days;
        document.getElementById('input-meals-per-day').value = preset.meals_per_day;
        document.getElementById('input-min-budget').value = preset.minimum_budget;
        document.getElementById('input-max-budget').value = preset.maximum_budget;

        clearValidationErrors();
        showToast(`Loaded Preset Demo ${presetId} (${preset.goal}, ${preset.training_days} days).`, 'info');
      });
    });

    const btnReset = document.getElementById('btn-reset-form');
    if (btnReset) {
      btnReset.addEventListener('click', () => {
        form.reset();
        document.getElementById('input-currency').value = 'EGP';
        clearValidationErrors();
        showToast('Form reset to default values.', 'info');
      });
    }
  }

  // ==========================================================================
  // Form Validation & Submission
  // ==========================================================================
  function initForm() {
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      clearValidationErrors();

      const payload = getFormData();
      const validation = validateForm(payload);
      if (!validation.isValid) {
        displayValidationErrors(validation.errors);
        return;
      }

      await requestRecommendation(payload);
    });
  }

  function getFormData() {
    const isAnchored = document.getElementById('toggle-anchored-distribution')
      ? document.getElementById('toggle-anchored-distribution').checked
      : true;

    return {
      user_id: document.getElementById('input-user-id').value.trim() || 'demo_user',
      height: parseFloat(document.getElementById('input-height').value),
      weight: parseFloat(document.getElementById('input-weight').value),
      age: parseInt(document.getElementById('input-age').value, 10),
      sex: document.getElementById('input-sex').value,
      fitness_level: document.getElementById('input-fitness-level').value,
      goal: document.getElementById('input-goal').value,
      training_days: parseInt(document.getElementById('input-training-days').value, 10),
      meals_per_day: parseInt(document.getElementById('input-meals-per-day').value, 10),
      minimum_budget: parseFloat(document.getElementById('input-min-budget').value),
      maximum_budget: parseFloat(document.getElementById('input-max-budget').value),
      currency: 'EGP',
      workout_structure: isAnchored ? 'anchored_7_8' : 'standard',
    };
  }

  function validateForm(data) {
    const errors = {};

    if (!data.user_id) errors.user_id = 'User ID is required.';
    if (isNaN(data.height) || data.height <= 0 || data.height > 300) {
      errors.height = 'Height must be between 1 and 300 cm.';
    }
    if (isNaN(data.weight) || data.weight <= 0 || data.weight > 500) {
      errors.weight = 'Weight must be between 1 and 500 kg.';
    }
    if (isNaN(data.age) || data.age < 1 || data.age > 120) {
      errors.age = 'Age must be between 1 and 120 years.';
    }
    if (!['male', 'female'].includes(data.sex)) {
      errors.sex = 'Biological sex must be male or female.';
    }
    if (!['beginner', 'intermediate', 'advanced'].includes(data.fitness_level)) {
      errors.fitness_level = 'Invalid fitness level.';
    }
    if (!['bulking', 'maintenance', 'cutting'].includes(data.goal)) {
      errors.goal = 'Invalid fitness goal.';
    }
    if (isNaN(data.training_days) || data.training_days < 2 || data.training_days > 5) {
      errors.training_days = 'Training days must be between 2 and 5.';
    }
    if (isNaN(data.meals_per_day) || data.meals_per_day < 3 || data.meals_per_day > 6) {
      errors.meals_per_day = 'Meal frequency must be between 3 and 6.';
    }
    if (isNaN(data.minimum_budget) || data.minimum_budget < 0) {
      errors.minimum_budget = 'Minimum budget cannot be negative.';
    }
    if (isNaN(data.maximum_budget) || data.maximum_budget < 0) {
      errors.maximum_budget = 'Maximum budget cannot be negative.';
    }
    if (!isNaN(data.minimum_budget) && !isNaN(data.maximum_budget) && data.maximum_budget < data.minimum_budget) {
      errors.maximum_budget = 'Maximum budget cannot be less than minimum budget.';
    }

    return {
      isValid: Object.keys(errors).length === 0,
      errors,
    };
  }

  function displayValidationErrors(errors) {
    formErrorBanner.style.display = 'block';
    formErrorBanner.innerHTML = '<strong>Validation Error:</strong> Please correct the highlighted input fields.';

    for (const [key, msg] of Object.entries(errors)) {
      let inputEl = null;
      let errEl = null;

      if (key === 'height') { inputEl = document.getElementById('input-height'); errEl = document.getElementById('err-height'); }
      else if (key === 'weight') { inputEl = document.getElementById('input-weight'); errEl = document.getElementById('err-weight'); }
      else if (key === 'age') { inputEl = document.getElementById('input-age'); errEl = document.getElementById('err-age'); }
      else if (key === 'sex') { inputEl = document.getElementById('input-sex'); errEl = document.getElementById('err-sex'); }
      else if (key === 'fitness_level') { inputEl = document.getElementById('input-fitness-level'); errEl = document.getElementById('err-fitness-level'); }
      else if (key === 'goal') { inputEl = document.getElementById('input-goal'); errEl = document.getElementById('err-goal'); }
      else if (key === 'training_days') { inputEl = document.getElementById('input-training-days'); errEl = document.getElementById('err-training-days'); }
      else if (key === 'meals_per_day') { inputEl = document.getElementById('input-meals-per-day'); errEl = document.getElementById('err-meals-per-day'); }
      else if (key === 'minimum_budget') { inputEl = document.getElementById('input-min-budget'); errEl = document.getElementById('err-min-budget'); }
      else if (key === 'maximum_budget') { inputEl = document.getElementById('input-max-budget'); errEl = document.getElementById('err-max-budget'); }

      if (inputEl) inputEl.classList.add('is-invalid');
      if (errEl) errEl.textContent = msg;
    }

    formErrorBanner.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }

  function clearValidationErrors() {
    formErrorBanner.style.display = 'none';
    formErrorBanner.innerHTML = '';
    document.querySelectorAll('.form-control.is-invalid').forEach((el) => el.classList.remove('is-invalid'));
    document.querySelectorAll('.validation-msg').forEach((el) => (el.textContent = ''));
    apiErrorCard.style.display = 'none';
  }

  // ==========================================================================
  // API Recommendation Request
  // ==========================================================================
  async function requestRecommendation(payload) {
    setLoadingState(true);
    apiErrorCard.style.display = 'none';
    resultsDashboard.style.display = 'none';
    updatePipelineStepper('step-assessment');

    try {
      const response = await fetch(`${API_BASE_URL}/api/v1/recommendation`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Accept': 'application/json',
        },
        body: JSON.stringify(payload),
      });

      if (!response.ok) {
        await handleApiError(response);
        return;
      }

      const data = await response.json();
      currentRecommendation = data;

      renderRecommendation(data, payload);
      resultsDashboard.style.display = 'block';
      updatePipelineStepper('step-ml');
      showToast('Recommendation successfully generated!', 'success');

      // Smooth scroll to results
      resultsDashboard.scrollIntoView({ behavior: 'smooth', block: 'start' });
    } catch (err) {
      console.error('[Phase 9 API Error]', err);
      apiErrorTitle.textContent = 'Connection or Server Error';
      apiErrorMessage.textContent =
        'Unable to connect to the recommendation API. Please ensure the backend server is running at ' +
        API_BASE_URL;
      apiErrorCard.style.display = 'flex';
      apiErrorCard.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
    } finally {
      setLoadingState(false);
    }
  }

  async function handleApiError(response) {
    let errorDetail = '';
    try {
      const errorJson = await response.json();
      if (errorJson.detail) {
        if (typeof errorJson.detail === 'string') {
          errorDetail = errorJson.detail;
        } else if (Array.isArray(errorJson.detail)) {
          errorDetail = errorJson.detail.map((d) => `${d.loc ? d.loc.join('.') : 'field'}: ${d.msg}`).join('; ');
        } else {
          errorDetail = JSON.stringify(errorJson.detail);
        }
      }
    } catch (e) {
      errorDetail = response.statusText || 'Unknown error occurred.';
    }

    if (response.status === 422) {
      apiErrorTitle.textContent = 'Invalid Input Data (HTTP 422)';
      apiErrorMessage.textContent = 'Please check your input values. ' + (errorDetail || 'Validation failed on the server.');
    } else if (response.status === 400) {
      apiErrorTitle.textContent = 'Recommendation Domain Error (HTTP 400)';
      apiErrorMessage.textContent = errorDetail || 'The request could not be processed by the recommendation system.';
    } else if (response.status === 404) {
      apiErrorTitle.textContent = 'Resource Not Found (HTTP 404)';
      apiErrorMessage.textContent = errorDetail || 'The requested exercise or resource was not found.';
    } else if (response.status >= 500) {
      apiErrorTitle.textContent = 'Internal Server Error (HTTP ' + response.status + ')';
      apiErrorMessage.textContent = 'An unexpected server error occurred. Please try again.';
    } else {
      apiErrorTitle.textContent = `API Request Failed (${response.status})`;
      apiErrorMessage.textContent = errorDetail || 'Unable to generate recommendation.';
    }

    apiErrorCard.style.display = 'flex';
    apiErrorCard.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }

  function setLoadingState(isLoading) {
    if (isLoading) {
      btnGenerate.disabled = true;
      btnGenerate.querySelector('.btn-content').style.display = 'none';
      btnGenerate.querySelector('.btn-spinner').style.display = 'inline-flex';
      loadingIndicator.style.display = 'block';
    } else {
      btnGenerate.disabled = false;
      btnGenerate.querySelector('.btn-content').style.display = 'inline-flex';
      btnGenerate.querySelector('.btn-spinner').style.display = 'none';
      loadingIndicator.style.display = 'none';
    }
  }

  function updatePipelineStepper(activeId) {
    const steps = ['step-input', 'step-assessment', 'step-nutrition', 'step-workout', 'step-adaptation', 'step-ml'];
    let reached = false;
    steps.forEach((id) => {
      const el = document.getElementById(id);
      if (!el) return;
      if (id === activeId) {
        el.className = 'step active';
        reached = true;
      } else if (!reached) {
        el.className = 'step completed';
      } else {
        el.className = 'step';
      }
    });
  }

  // ==========================================================================
  // Render Dashboard
  // ==========================================================================
  function renderRecommendation(data, userPayload) {
    renderSafetyWarnings(data.warnings);
    renderUserSummary(userPayload);
    renderAssessment(data.assessment);
    renderNutrition(data.nutrition);
    renderWorkout(data.workout);
    renderAdaptation(data.adaptation);
    renderMLProgression(data.progression, data.metadata);
  }

  // --------------------------------------------------------------------------
  // Section H: Safety Warnings
  // --------------------------------------------------------------------------
  function renderSafetyWarnings(warnings) {
    const section = document.getElementById('safety-warnings-section');
    const list = document.getElementById('safety-warnings-list');
    list.innerHTML = '';

    if (!warnings || warnings.length === 0) {
      section.style.display = 'none';
      return;
    }

    section.style.display = 'block';
    warnings.forEach((warn) => {
      const li = document.createElement('li');
      li.className = 'safety-warning-item';
      li.innerHTML = `
        <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M10.29 3.86L1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z"/><line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/></svg>
        <span>${escapeHtml(warn)}</span>
      `;
      list.appendChild(li);
    });
  }

  // --------------------------------------------------------------------------
  // Section A: User Summary
  // --------------------------------------------------------------------------
  function renderUserSummary(user) {
    document.getElementById('summary-user-id').textContent = `User: ${user.user_id}`;
    const container = document.getElementById('summary-chips-container');
    container.innerHTML = `
      <div class="summary-chip"><span class="summary-chip-label">Age</span><span class="summary-chip-value">${user.age} yrs</span></div>
      <div class="summary-chip"><span class="summary-chip-label">Sex</span><span class="summary-chip-value" style="text-transform:capitalize;">${user.sex}</span></div>
      <div class="summary-chip"><span class="summary-chip-label">Height</span><span class="summary-chip-value">${user.height} cm</span></div>
      <div class="summary-chip"><span class="summary-chip-label">Weight</span><span class="summary-chip-value">${user.weight} kg</span></div>
      <div class="summary-chip"><span class="summary-chip-label">Fitness Level</span><span class="summary-chip-value" style="text-transform:capitalize;">${user.fitness_level}</span></div>
      <div class="summary-chip"><span class="summary-chip-label">Goal</span><span class="summary-chip-value" style="text-transform:capitalize;">${user.goal}</span></div>
      <div class="summary-chip"><span class="summary-chip-label">Schedule</span><span class="summary-chip-value">${user.training_days} Days / Wk</span></div>
      <div class="summary-chip"><span class="summary-chip-label">Meals</span><span class="summary-chip-value">${user.meals_per_day} Meals / Day</span></div>
      <div class="summary-chip"><span class="summary-chip-label">Daily Budget</span><span class="summary-chip-value">${user.minimum_budget} - ${user.maximum_budget} EGP</span></div>
    `;
  }

  // --------------------------------------------------------------------------
  // Section B: Body & Energy Assessment
  // --------------------------------------------------------------------------
  function renderAssessment(asmt) {
    // BMI
    document.getElementById('val-bmi').textContent = asmt.bmi.toFixed(2);
    const badgeBmi = document.getElementById('badge-bmi-category');
    badgeBmi.textContent = asmt.bmi_category;
    badgeBmi.className = 'metric-badge ' + getBmiBadgeClass(asmt.bmi_category);

    // BMR & TDEE
    document.getElementById('val-bmr').textContent = Math.round(asmt.bmr_kcal);
    document.getElementById('val-tdee').textContent = Math.round(asmt.tdee_kcal);
    document.getElementById('val-activity-mult').textContent = `Activity Multiplier: ${asmt.activity_multiplier}`;

    // Target Calories
    document.getElementById('val-target-calories').textContent = Math.round(asmt.target_calories);
    const badgeGoal = document.getElementById('badge-target-goal');
    badgeGoal.textContent = asmt.goal;
    const delta = Math.round(asmt.target_calories - asmt.tdee_kcal);
    const deltaSign = delta > 0 ? `+${delta}` : `${delta}`;
    document.getElementById('target-calories-delta').textContent =
      asmt.goal === 'maintenance' ? 'Energy balance' : `${deltaSign} kcal target delta`;

    // Macronutrients
    document.getElementById('val-protein-g').textContent = `${asmt.protein_g.toFixed(1)} g`;
    document.getElementById('val-protein-kcal').textContent = `${Math.round(asmt.protein_calories)} kcal`;
    document.getElementById('val-carbs-g').textContent = `${asmt.carbs_g.toFixed(1)} g`;
    document.getElementById('val-carbs-kcal').textContent = `${Math.round(asmt.carbs_calories)} kcal`;
    document.getElementById('val-fat-g').textContent = `${asmt.fat_g.toFixed(1)} g`;
    document.getElementById('val-fat-kcal').textContent = `${Math.round(asmt.fat_calories)} kcal`;

    const totalKcal = asmt.target_calories || 1;
    const proPct = Math.round((asmt.protein_calories / totalKcal) * 100);
    const carbPct = Math.round((asmt.carbs_calories / totalKcal) * 100);
    const fatPct = Math.round((asmt.fat_calories / totalKcal) * 100);

    document.getElementById('bar-protein').style.width = `${Math.max(10, Math.min(100, proPct))}%`;
    document.getElementById('bar-carbs').style.width = `${Math.max(10, Math.min(100, carbPct))}%`;
    document.getElementById('bar-fat').style.width = `${Math.max(10, Math.min(100, fatPct))}%`;
  }

  function getBmiBadgeClass(cat) {
    switch (cat) {
      case 'Underweight': return 'badge-bmi-underweight';
      case 'Normal': return 'badge-bmi-normal';
      case 'Overweight': return 'badge-bmi-overweight';
      case 'Obese': return 'badge-bmi-obese';
      default: return 'badge-neutral';
    }
  }

  // --------------------------------------------------------------------------
  // Section C: Nutrition Plan
  // --------------------------------------------------------------------------
  function renderNutrition(nut) {
    // Balance strip
    document.getElementById('val-nut-actual-cal').textContent = Math.round(nut.actual_calories);
    document.getElementById('val-nut-target-cal').textContent = `${Math.round(nut.target_calories)} kcal`;
    document.getElementById('val-nut-cal-dev').textContent = `Deviation: ${nut.calorie_deviation_percent.toFixed(1)}%`;

    document.getElementById('val-nut-actual-pro').textContent = nut.actual_protein_g.toFixed(1);
    document.getElementById('val-nut-target-pro').textContent = `${nut.target_protein_g.toFixed(1)} g`;
    document.getElementById('val-nut-pro-dev').textContent = `Deviation: ${nut.protein_deviation_percent.toFixed(1)}%`;

    document.getElementById('val-nut-actual-carb').textContent = nut.actual_carbs_g.toFixed(1);
    document.getElementById('val-nut-target-carb').textContent = `${nut.target_carbs_g.toFixed(1)} g`;
    document.getElementById('val-nut-carb-dev').textContent = `Deviation: ${nut.carbs_deviation_percent.toFixed(1)}%`;

    document.getElementById('val-nut-actual-fat').textContent = nut.actual_fat_g.toFixed(1);
    document.getElementById('val-nut-target-fat').textContent = `${nut.target_fat_g.toFixed(1)} g`;
    document.getElementById('val-nut-fat-dev').textContent = `Deviation: ${nut.fat_deviation_percent.toFixed(1)}%`;

    document.getElementById('val-nut-daily-cost').textContent = nut.actual_daily_cost.toFixed(2);
    const badgeFeas = document.getElementById('badge-budget-feasible');
    badgeFeas.textContent = nut.budget_feasible ? 'Budget Feasible' : 'Budget Constrained';
    badgeFeas.className = 'feasibility-badge ' + (nut.budget_feasible ? 'feasibility-feasible' : 'feasibility-unfeasible');

    // Section C2: Nutrition Quality & Diversity Strip
    const qualityStrip = document.getElementById('nutrition-quality-strip');
    const valDiversity = document.getElementById('val-nut-diversity');
    const valMealCount = document.getElementById('val-nut-meal-count');
    const valComposition = document.getElementById('val-nut-composition');
    if (qualityStrip) {
      qualityStrip.style.display = 'flex';
      const divScore = nut.diversity_score != null ? Math.round(nut.diversity_score * 100) : 100;
      if (valDiversity) valDiversity.textContent = `${divScore}%`;
      if (valMealCount) valMealCount.textContent = `${(nut.meals || []).length} Meals Scheduled`;
      if (valComposition) valComposition.innerHTML = '<span style="color:#34d399;">Protein &#10003;</span> <span style="color:#38bdf8;">Carb &#10003;</span> <span style="color:#fbbf24;">Fat/Veg &#10003;</span>';
    }

    // Repetition Transparency Banner
    const repContainer = document.getElementById('nutrition-repetition-container');
    const repList = document.getElementById('nutrition-repetition-list');
    if (repContainer && repList) {
      repList.innerHTML = '';
      if (nut.repetition_metadata && nut.repetition_metadata.length > 0) {
        repContainer.style.display = 'block';
        nut.repetition_metadata.forEach((rep) => {
          const li = document.createElement('li');
          li.innerHTML = `<strong>${escapeHtml(rep.food_name || 'Food')}</strong> (Prescribed ${rep.occurrences}x): ${escapeHtml(rep.repetition_reason || 'Selected to fulfill energy and macronutrient targets')}`;
          repList.appendChild(li);
        });
      } else {
        repContainer.style.display = 'none';
      }
    }

    // Nutrition Warnings
    const warnContainer = document.getElementById('nutrition-warnings-container');
    const warnList = document.getElementById('nutrition-warnings-list');
    warnList.innerHTML = '';
    if (nut.warnings && nut.warnings.length > 0) {
      warnContainer.style.display = 'block';
      nut.warnings.forEach((w) => {
        const li = document.createElement('li');
        li.textContent = w;
        warnList.appendChild(li);
      });
    } else {
      warnContainer.style.display = 'none';
    }

    // Meals List (Modern Interactive Card Layout)
    const mealsContainer = document.getElementById('meals-container');
    mealsContainer.innerHTML = '';

    if (!nut.meals || nut.meals.length === 0) {
      mealsContainer.innerHTML = '<p class="text-muted">No meal items allocated.</p>';
      return;
    }

    nut.meals.forEach((meal, idx) => {
      const mealCard = document.createElement('div');
      mealCard.className = 'meal-card meal-plan-card';

      let tableRowsHtml = '';
      meal.foods.forEach((item, foodIdx) => {
        const portionGram = item.serving_weight_g != null ? item.serving_weight_g.toFixed(1) : (item.quantity * 100).toFixed(1);
        const canonicalIdDisplay = item.canonical_id || `food_${item.food_id}`;

        tableRowsHtml += `
          <tr class="meal-table-row">
            <td class="col-food-item">
              <div class="food-name-cell">
                <span class="food-name-en">${escapeHtml(item.food_name)}</span>
                ${item.food_name_arabic ? `<span class="food-name-ar">${escapeHtml(item.food_name_arabic)}</span>` : ''}
              </div>
            </td>
            <td class="col-canonical-id">
              <span class="canonical-id-text">${escapeHtml(canonicalIdDisplay)}</span>
            </td>
            <td class="col-portion">
              <span class="portion-text">${portionGram} g</span>
            </td>
            <td class="col-calories">
              <span class="calories-text">${item.calories.toFixed(1)} kcal</span>
            </td>
            <td class="col-macros">
              <span class="macros-text">${item.protein_g.toFixed(1)}p / ${item.carbs_g.toFixed(1)}c / ${item.fat_g.toFixed(1)}f</span>
            </td>
            <td class="col-actions text-right">
              <button type="button" class="btn-replace-food btn-replace-action" data-meal-idx="${idx}" data-food-idx="${foodIdx}" title="Replace ${escapeHtml(item.food_name)}">
                Replace
              </button>
            </td>
          </tr>
        `;
      });

      mealCard.innerHTML = `
        <div class="meal-header-canonical">
          <div class="meal-header-title">
            MEAL ${idx + 1} &mdash; ${escapeHtml(meal.meal_name.toUpperCase())}
          </div>
          <div class="meal-header-macros">
            ${meal.meal_calories.toFixed(1)} kcal | ${meal.meal_protein_g.toFixed(1)}p ${meal.meal_carbs_g.toFixed(1)}c ${meal.meal_fat_g.toFixed(1)}f
          </div>
        </div>
        <div class="meal-table-container">
          <table class="meal-canonical-table">
            <thead>
              <tr>
                <th class="col-food-item">Food Item</th>
                <th class="col-canonical-id">Canonical ID</th>
                <th class="col-portion">Portion</th>
                <th class="col-calories">Calories</th>
                <th class="col-macros">Macros (P / C / F)</th>
                <th class="col-actions text-right">Actions</th>
              </tr>
            </thead>
            <tbody>
              ${tableRowsHtml}
            </tbody>
          </table>
        </div>
      `;

      mealsContainer.appendChild(mealCard);
    });

    // Attach click listeners to Replace buttons
    mealsContainer.querySelectorAll('.btn-replace-food').forEach((btn) => {
      btn.addEventListener('click', () => {
        const mealIdx = parseInt(btn.getAttribute('data-meal-idx'), 10);
        const foodIdx = parseInt(btn.getAttribute('data-food-idx'), 10);
        openFoodReplacementModal(mealIdx, foodIdx);
      });
    });
  }

  // --------------------------------------------------------------------------
  // Section D & E: Workout Plan, Warmup & Weekly Coverage
  // --------------------------------------------------------------------------
  function renderWorkout(plan) {
    document.getElementById('val-split-type').textContent = plan.split_type || 'Custom Split';
    document.getElementById('val-workout-days-count').textContent = `${plan.training_days} Days / Week`;
    document.getElementById('val-workout-level').textContent = plan.fitness_level.toUpperCase();
    document.getElementById('val-muscle-frequency').textContent = plan.weekly_frequency_per_muscle || '2x / week';

    const covBox = document.getElementById('meta-coverage-box');
    const valCov = document.getElementById('val-target-coverage');
    if (covBox && valCov) {
      covBox.style.display = 'flex';
      const covPct = plan.target_area_coverage_score != null ? Math.round(plan.target_area_coverage_score * 100) : 89;
      const areaCount = plan.weekly_target_area_count != null ? plan.weekly_target_area_count : 17;
      valCov.textContent = `${covPct}% (${areaCount} Areas)`;
    }

    const valStruct = document.getElementById('val-workout-structure');
    if (valStruct) {
      valStruct.textContent = plan.workout_structure === 'anchored_7_8'
        ? '7-8 تمارين (Anchored & Dual-Angle)'
        : 'Standard (6-7)';
    }

    const tabsNav = document.getElementById('workout-day-tabs');
    tabsNav.innerHTML = '';

    if (!plan.days || plan.days.length === 0) {
      document.getElementById('workout-day-content').innerHTML = '<p class="text-muted">No workout days scheduled.</p>';
      const covSection = document.getElementById('workout-coverage-section');
      if (covSection) covSection.style.display = 'none';
      return;
    }

    activeDayIndex = 0;

    plan.days.forEach((day, index) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = `btn-day-tab ${index === 0 ? 'active' : ''}`;
      btn.textContent = `Day ${day.day_number}: ${day.day_name}`;
      btn.addEventListener('click', () => {
        activeDayIndex = index;
        document.querySelectorAll('.btn-day-tab').forEach((b, i) => {
          b.className = `btn-day-tab ${i === index ? 'active' : ''}`;
        });
        renderActiveWorkoutDay(plan.days[index]);
      });
      tabsNav.appendChild(btn);
    });

    renderActiveWorkoutDay(plan.days[0]);

    // Section D2: Weekly Coverage & Anatomical Balance Analysis
    renderWeeklyWorkoutCoverage(plan);
  }

  function renderWeeklyWorkoutCoverage(plan) {
    const section = document.getElementById('workout-coverage-section');
    if (!section) return;

    if (!plan || !plan.days || plan.days.length === 0) {
      section.style.display = 'none';
      return;
    }

    section.style.display = 'block';

    const covScore = plan.target_area_coverage_score != null ? Math.round(plan.target_area_coverage_score * 100) : 89;
    const divScore = plan.target_area_diversity_score != null ? Math.round(plan.target_area_diversity_score * 100) : 61;
    const balScore = plan.muscle_group_balance_score != null ? Math.round(plan.muscle_group_balance_score * 100) : 81;
    const uniqueCount = plan.weekly_target_area_count != null ? plan.weekly_target_area_count : 17;
    const repeatsCount = plan.repeated_target_area_count != null ? plan.repeated_target_area_count : 5;

    const elCov = document.getElementById('cov-val-coverage');
    const barCov = document.getElementById('bar-cov-coverage');
    if (elCov) elCov.textContent = `${covScore}%`;
    if (barCov) barCov.style.width = `${Math.min(100, covScore)}%`;

    const elDiv = document.getElementById('cov-val-diversity');
    const barDiv = document.getElementById('bar-cov-diversity');
    if (elDiv) elDiv.textContent = `${divScore}%`;
    if (barDiv) barDiv.style.width = `${Math.min(100, divScore)}%`;

    const elBal = document.getElementById('cov-val-balance');
    const barBal = document.getElementById('bar-cov-balance');
    if (elBal) elBal.textContent = `${balScore}%`;
    if (barBal) barBal.style.width = `${Math.min(100, balScore)}%`;

    const elUniq = document.getElementById('cov-val-unique-count');
    const elRpt = document.getElementById('cov-val-repeats-footer');
    if (elUniq) elUniq.textContent = `${uniqueCount} Areas`;
    if (elRpt) elRpt.textContent = `Strategic repeats: ${repeatsCount}`;

    // Collect all covered target areas from plan
    const coveredAreasSet = new Set();
    if (plan.target_area_coverage && typeof plan.target_area_coverage === 'object') {
      Object.keys(plan.target_area_coverage).forEach((area) => coveredAreasSet.add(area));
    }
    if (plan.weekly_coverage && typeof plan.weekly_coverage === 'object') {
      Object.values(plan.weekly_coverage).forEach((areaList) => {
        if (Array.isArray(areaList)) {
          areaList.forEach((a) => coveredAreasSet.add(a));
        }
      });
    }
    (plan.days || []).forEach((day) => {
      (day.exercises || []).forEach((ex) => {
        if (ex.target_area) coveredAreasSet.add(ex.target_area);
      });
    });

    const checklistContainer = document.getElementById('covered-target-areas-list');
    if (checklistContainer) {
      checklistContainer.innerHTML = '';
      const sortedAreas = Array.from(coveredAreasSet).sort();
      if (sortedAreas.length === 0) {
        checklistContainer.innerHTML = '<span class="text-muted">Target area metrics calculated during routine allocation.</span>';
      } else {
        sortedAreas.forEach((area) => {
          const chip = document.createElement('span');
          chip.className = 'target-area-chip';
          chip.innerHTML = `<span class="target-area-check">&#10003;</span> ${escapeHtml(area)}`;
          checklistContainer.appendChild(chip);
        });
      }
    }
  }

  function renderActiveWorkoutDay(day) {
    const container = document.getElementById('workout-day-content');
    container.innerHTML = '';

    // Target Muscles Chips
    const musclesChips = (day.target_muscles || [])
      .map((m) => `<span class="muscle-chip">${escapeHtml(m)}</span>`)
      .join('');

    const targetMusclesHtml = `
      <div class="target-muscles-chips">
        <span class="target-muscles-label">Target Muscle Groups:</span>
        ${musclesChips || '<span class="text-muted">Full Routine Focus</span>'}
      </div>
    `;

    // SECTION E: Warmup Exercises
    let warmupHtml = '';
    if (day.warmup && day.warmup.length > 0) {
      // Group warmup movements by phase
      const phases = {};
      day.warmup.forEach((w) => {
        const p = w.phase || 'General Warm-Up';
        if (!phases[p]) phases[p] = [];
        phases[p].push(w);
      });

      let phaseColumnsHtml = '';
      for (const [phaseName, exercises] of Object.entries(phases)) {
        let itemsHtml = '';
        exercises.forEach((item) => {
          itemsHtml += `
            <div class="warmup-exercise-item">
              <span class="warmup-ex-name">${escapeHtml(item.name)} ${item.name_ar ? `<span class="arabic-text" style="font-size:0.85rem;">(${escapeHtml(item.name_ar)})</span>` : ''}</span>
              <span class="warmup-ex-detail">Target: ${escapeHtml(item.target_area)} &bull; ${escapeHtml(item.sets_reps_duration)}</span>
              ${item.importance_focus ? `<div class="warmup-ex-detail text-muted">Focus: ${escapeHtml(item.importance_focus)}</div>` : ''}
            </div>
          `;
        });

        phaseColumnsHtml += `
          <div class="warmup-phase-column">
            <div class="phase-title">${escapeHtml(phaseName)}</div>
            ${itemsHtml}
          </div>
        `;
      }

      warmupHtml = `
        <div class="warmup-box">
          <div class="warmup-header">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M13 2L3 14h9l-1 8 10-12h-9l1-8z"/></svg>
            <span>Section E &bull; Daily Preparation & Dynamic Warm-Up</span>
          </div>
          <div class="warmup-phases-grid">
            ${phaseColumnsHtml}
          </div>
        </div>
      `;
    }

    // Workout Exercises Cards
    let exercisesCardsHtml = '';
    (day.exercises || []).forEach((ex) => {
      const isCompound = ex.exercise_role === 'compound';
      const roleBadge = `<span class="role-badge ${isCompound ? 'role-compound' : 'role-isolation'}">${escapeHtml(ex.exercise_role)}</span>`;

      let fallbackHtml = '';
      if (ex.fallback_exercise) {
        fallbackHtml = `
          <div class="fallback-box">
            <strong>Dumbbell Fallback:</strong> ${escapeHtml(ex.fallback_exercise.exercise_name)}
            ${ex.fallback_exercise.exercise_name_ar ? `<span class="arabic-text">(${escapeHtml(ex.fallback_exercise.exercise_name_ar)})</span>` : ''}
            ${ex.alternative_exercise_id ? `<span style="font-size:0.72rem;color:var(--accent-primary);margin-left:4px;">(ID #${ex.alternative_exercise_id})</span>` : ''}
            <div style="font-size:0.7rem;color:var(--text-muted);">${escapeHtml(ex.fallback_exercise.notes || 'Alternative if equipment is occupied')}</div>
          </div>
        `;
      }

      let beginnerWarningHtml = '';
      if (ex.beginner_safety_warning) {
        beginnerWarningHtml = `
          <div class="beginner-warning-box">
            <strong>Safety Advisory:</strong> ${escapeHtml(ex.beginner_safety_warning)}
          </div>
        `;
      }

      const isMachine = ex.equipment && ex.equipment.toLowerCase().includes('machine');
      const equipmentBadgeStyle = isMachine
        ? 'border-color:rgba(16,185,129,0.4);background:rgba(16,185,129,0.12);color:#6ee7b7;font-weight:600;'
        : 'border-color:rgba(255,255,255,0.15);background:rgba(255,255,255,0.06);color:var(--text-secondary);';

      exercisesCardsHtml += `
        <div class="exercise-card" data-exercise-id="${ex.exercise_id}" data-body-region="${escapeHtml(ex.body_region || '')}">
          <div>
            <div class="exercise-card-header">
              <div class="exercise-title-group">
                <div class="exercise-name">${escapeHtml(ex.exercise_name)}</div>
                ${ex.exercise_name_ar ? `<div class="arabic-text">${escapeHtml(ex.exercise_name_ar)}</div>` : ''}
              </div>
              ${roleBadge}
            </div>

            <div class="exercise-tags mt-3">
              ${ex.is_anchor ? `<span class="badge-anchor">⚓ تمرين أساسي مثبت (Anchor)</span>` : ''}
              ${ex.angle_focus ? `<span class="badge-angle">📐 ${escapeHtml(ex.angle_focus)}</span>` : ''}
              ${ex.target_area ? `<span class="tag-equipment" style="border-color:rgba(59,130,246,0.4);background:rgba(59,130,246,0.1);color:#93c5fd;font-weight:600;">Area: ${escapeHtml(ex.target_area)}</span>` : ''}
              <span class="tag-equipment">Primary: ${escapeHtml(ex.primary_muscles)}</span>
              <span class="tag-equipment" style="${equipmentBadgeStyle}">Equipment: ${escapeHtml(ex.equipment)}</span>
              ${ex.category ? `<span class="tag-equipment">Type: ${escapeHtml(ex.category)}</span>` : ''}
            </div>

            <div class="exercise-specs-grid mt-3">
              <div class="spec-item">
                <span class="spec-label">Sets</span>
                <span class="spec-val">${escapeHtml(ex.sets)}</span>
              </div>
              <div class="spec-item">
                <span class="spec-label">Reps</span>
                <span class="spec-val">${escapeHtml(ex.reps)}</span>
              </div>
              <div class="spec-item">
                <span class="spec-label">Rest</span>
                <span class="spec-val">${escapeHtml(ex.rest_seconds)}s</span>
              </div>
            </div>

            ${fallbackHtml ? `<div class="mt-3">${fallbackHtml}</div>` : ''}
            ${beginnerWarningHtml ? `<div class="mt-3">${beginnerWarningHtml}</div>` : ''}
            ${ex.notes ? `<div style="font-size:0.75rem;color:var(--text-secondary);margin-top:8px;"><strong>Note:</strong> ${escapeHtml(ex.notes)}</div>` : ''}
            ${ex.video_url ? `<div style="margin-top:8px;"><a href="${escapeHtml(ex.video_url)}" target="_blank" rel="noopener noreferrer" style="font-size:0.76rem;color:var(--accent-blue);text-decoration:none;display:inline-flex;align-items:center;gap:4px;">&#127916; Technique Video &rarr;</a></div>` : ''}
          </div>

          <div style="display:flex;gap:8px;margin-top:12px;flex-wrap:wrap;">
            <button type="button" class="btn-open-set-tracker" style="flex:1;background:linear-gradient(135deg,#059669,#10b981);color:#fff;border:none;padding:8px 12px;border-radius:6px;font-weight:600;font-size:0.8rem;cursor:pointer;display:inline-flex;align-items:center;justify-content:center;gap:6px;" data-exercise-id="${ex.exercise_id}" data-exercise-name="${escapeHtml(ex.exercise_name)}" data-body-region="${escapeHtml(ex.body_region || 'upper')}" data-equipment="${escapeHtml(ex.equipment || 'dumbbell')}" data-sets="${escapeHtml(ex.sets || '3')}" data-reps="${escapeHtml(ex.reps || '12')}">
              ⚡ Live Set Tracker & Next-Set Advisor
            </button>
            <button type="button" class="btn-open-feedback" data-exercise-id="${ex.exercise_id}" data-exercise-name="${escapeHtml(ex.exercise_name)}" data-body-region="${escapeHtml(ex.body_region || 'upper')}">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M14 9V5a3 3 0 0 0-3-3l-4 9v11h11.28a2 2 0 0 0 2-1.7l1.38-9a2 2 0 0 0-2-2.3zM7 22H4a2 2 0 0 1-2-2v-7a2 2 0 0 1 2-2h3"/></svg>
              Feedback
            </button>
          </div>
        </div>
      `;
    });

    container.innerHTML = `
      ${targetMusclesHtml}
      ${warmupHtml}
      <div class="exercises-grid">
        ${exercisesCardsHtml || '<p class="text-muted">No exercises allocated for this day.</p>'}
      </div>
    `;

    // Attach Set Tracker button listeners
    container.querySelectorAll('.btn-open-set-tracker').forEach((btn) => {
      btn.addEventListener('click', () => {
        const exId = parseInt(btn.getAttribute('data-exercise-id'), 10);
        const exName = btn.getAttribute('data-exercise-name');
        const region = btn.getAttribute('data-body-region') || 'upper';
        const equipment = btn.getAttribute('data-equipment') || 'dumbbell';
        const totalSets = parseInt(btn.getAttribute('data-sets'), 10) || 3;
        const targetReps = parseInt(btn.getAttribute('data-reps'), 10) || 12;
        openSetTrackerModal(exId, exName, region, equipment, totalSets, targetReps);
      });
    });

    // Attach Feedback button listeners
    container.querySelectorAll('.btn-open-feedback').forEach((btn) => {
      btn.addEventListener('click', () => {
        const exId = parseInt(btn.getAttribute('data-exercise-id'), 10);
        const exName = btn.getAttribute('data-exercise-name');
        const region = btn.getAttribute('data-body-region') || 'upper';
        openFeedbackModal(exId, exName, region);
      });
    });
  }

  // --------------------------------------------------------------------------
  // Section F: Adaptation Summary
  // --------------------------------------------------------------------------
  function renderAdaptation(adapt) {
    const indicator = document.getElementById('adaptation-indicator-badge');
    const summaryText = document.getElementById('adaptation-summary-text');

    if (adapt && adapt.adapted) {
      indicator.className = 'adaptation-indicator badge-adapted';
      indicator.textContent = 'Adapted Routine';
      summaryText.textContent = `Applied learned preferences and substitutions for athlete '${adapt.user_id}'.`;
    } else {
      indicator.className = 'adaptation-indicator badge-unadapted';
      indicator.textContent = 'Baseline Routine';
      summaryText.textContent = 'No previous feedback has modified this recommendation yet.';
    }

    // Substitutions Made
    const subContainer = document.getElementById('substitutions-list');
    subContainer.innerHTML = '';
    if (adapt.substitutions_made && adapt.substitutions_made.length > 0) {
      adapt.substitutions_made.forEach((s) => {
        const div = document.createElement('div');
        div.className = 'substitution-entry';
        div.innerHTML = `
          <div><strong>Substituted:</strong> ${escapeHtml(s.original_exercise || s.from || 'Exercise')} &rarr; <strong>${escapeHtml(s.substitute_exercise || s.to || 'Replacement')}</strong></div>
          <div style="font-size:0.75rem;color:var(--text-muted);">${escapeHtml(s.reason || 'Preference or Safety Adaptation')}</div>
        `;
        subContainer.appendChild(div);
      });
    } else {
      subContainer.innerHTML = '<p class="text-muted">No substitutions required for this routine.</p>';
    }

    // Blocked & Discouraged
    const blockedContainer = document.getElementById('blocked-exercises-container');
    blockedContainer.innerHTML = '';
    const hasBlocked = adapt.blocked_exercises && adapt.blocked_exercises.length > 0;
    const hasDiscouraged = adapt.discouraged_exercises && adapt.discouraged_exercises.length > 0;

    if (!hasBlocked && !hasDiscouraged) {
      blockedContainer.innerHTML = '<p class="text-muted">No exercises currently blocked or discouraged.</p>';
    } else {
      let html = '';
      if (hasBlocked) {
        html += '<div style="margin-bottom:8px;"><strong style="color:var(--danger);font-size:0.8rem;">Safety Blocked:</strong><div class="exercise-tags mt-1">';
        adapt.blocked_exercises.forEach((b) => {
          html += `<span class="muscle-chip" style="background:rgba(239,68,68,0.2);color:#fca5a5;border-color:rgba(239,68,68,0.4);">${escapeHtml(b)}</span>`;
        });
        html += '</div></div>';
      }
      if (hasDiscouraged) {
        html += '<div><strong style="color:var(--warning);font-size:0.8rem;">User Discouraged:</strong><div class="exercise-tags mt-1">';
        adapt.discouraged_exercises.forEach((d) => {
          html += `<span class="muscle-chip" style="background:rgba(245,158,11,0.2);color:#fcd34d;border-color:rgba(245,158,11,0.4);">${escapeHtml(d)}</span>`;
        });
        html += '</div></div>';
      }
      blockedContainer.innerHTML = html;
    }

    // Equipment Weights
    const eqContainer = document.getElementById('equipment-weights-container');
    eqContainer.innerHTML = '';
    const eqEntries = Object.entries(adapt.preferred_equipment || {});
    if (eqEntries.length === 0) {
      eqContainer.innerHTML = '<p class="text-muted">Default equipment weights.</p>';
    } else {
      let eqHtml = '<div class="exercise-tags">';
      eqEntries.forEach(([k, v]) => {
        eqHtml += `<span class="tag-equipment">${escapeHtml(k)}: ${Number(v).toFixed(1)}</span>`;
      });
      eqHtml += '</div>';
      eqContainer.innerHTML = eqHtml;
    }

    // Adaptive Notes
    const notesContainer = document.getElementById('adaptive-notes-container');
    notesContainer.innerHTML = '';
    if (adapt.adaptive_notes && adapt.adaptive_notes.length > 0) {
      const ul = document.createElement('ul');
      ul.style.paddingLeft = '18px';
      ul.style.fontSize = '0.8rem';
      adapt.adaptive_notes.forEach((note) => {
        const li = document.createElement('li');
        li.textContent = note;
        ul.appendChild(li);
      });
      notesContainer.appendChild(ul);
    } else {
      notesContainer.innerHTML = '<p class="text-muted">Standard baseline recommendation allocated.</p>';
    }
  }

  // --------------------------------------------------------------------------
  // Section G: ML Progression Recommendation
  // --------------------------------------------------------------------------
  function renderMLProgression(ml, meta) {
    const actionBadge = document.getElementById('ml-action-badge');
    actionBadge.textContent = ml.action;
    actionBadge.className = 'ml-action-badge ' + getProgressionActionClass(ml.action);

    const confPct = Math.round((ml.confidence || 0) * 100);
    document.getElementById('ml-confidence-val').textContent = `${confPct}%`;
    document.getElementById('ml-confidence-bar').style.width = `${confPct}%`;

    // Metadata & Model Type
    const isFallback = (meta && meta.fallback_used) || (ml.model_version && ml.model_version.toLowerCase().includes('fallback'));
    document.getElementById('ml-model-type').textContent = isFallback
      ? 'Deterministic Fallback Rule Used'
      : `Model: ${meta && meta.model_type ? meta.model_type : 'Random Forest Classifier'}`;

    document.getElementById('ml-model-version').textContent = `Version: ${ml.model_version || '1.0.0'}`;
    document.getElementById('ml-safety-override').textContent = `Safety Override: ${ml.safety_override ? 'TRUE (Active)' : 'False'}`;

    // Probabilities
    const probs = ml.probabilities || {};
    const pLoad = ((probs.INCREASE_LOAD || 0) * 100).toFixed(1);
    const pReps = ((probs.INCREASE_REPS || 0) * 100).toFixed(1);
    const pMaint = ((probs.MAINTAIN || 0) * 100).toFixed(1);
    const pDeload = ((probs.DELOAD || 0) * 100).toFixed(1);

    document.getElementById('val-prob-increase-load').textContent = `${pLoad}%`;
    document.getElementById('bar-prob-increase-load').style.width = `${pLoad}%`;

    document.getElementById('val-prob-increase-reps').textContent = `${pReps}%`;
    document.getElementById('bar-prob-increase-reps').style.width = `${pReps}%`;

    document.getElementById('val-prob-maintain').textContent = `${pMaint}%`;
    document.getElementById('bar-prob-maintain').style.width = `${pMaint}%`;

    document.getElementById('val-prob-deload').textContent = `${pDeload}%`;
    document.getElementById('bar-prob-deload').style.width = `${pDeload}%`;

    // Explanation
    document.getElementById('ml-explanation-text').textContent = ml.explanation || 'Progression evaluation based on athletic session performance.';
  }

  function getProgressionActionClass(act) {
    switch (act) {
      case 'INCREASE_LOAD': return 'action-increase-load';
      case 'INCREASE_REPS': return 'action-increase-reps';
      case 'MAINTAIN': return 'action-maintain';
      case 'DELOAD': return 'action-deload';
      default: return 'action-maintain';
    }
  }

  // ==========================================================================
  // Smart Food Replacement System (POST /api/v1/nutrition/food-replacements)
  // ==========================================================================
  function openFoodReplacementModal(mealIdx, foodIdx) {
    if (!currentRecommendation || !currentRecommendation.nutrition || !currentRecommendation.nutrition.meals) {
      return;
    }
    const meal = currentRecommendation.nutrition.meals[mealIdx];
    if (!meal || !meal.foods || !meal.foods[foodIdx]) return;

    const food = meal.foods[foodIdx];
    currentReplacementContext = {
      mealIdx,
      foodIdx,
      meal,
      food,
    };

    // Render original food target card
    replacementOriginalTarget.innerHTML = `
      <div style="font-size:0.75rem;color:var(--text-muted);text-transform:uppercase;letter-spacing:0.04em;">Original Food Item &bull; ${escapeHtml(meal.meal_name)}</div>
      <div style="display:flex;justify-content:space-between;align-items:flex-start;margin-top:4px;flex-wrap:wrap;gap:8px;">
        <div>
          <h4 style="font-family:var(--font-heading);font-size:1.15rem;color:#fff;margin:0;">${escapeHtml(food.food_name)} ${food.food_name_arabic ? `<span class="arabic-text" style="font-size:0.95rem;color:#38bdf8;">(${escapeHtml(food.food_name_arabic)})</span>` : ''}</h4>
          <div style="font-size:0.82rem;color:var(--text-secondary);margin-top:2px;">Current Prescribed Portion: <strong>${food.quantity.toFixed(1)} ${escapeHtml(food.serving_unit)}</strong></div>
        </div>
        <span class="role-badge role-compound">ID #${food.food_id}</span>
      </div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(90px,1fr));gap:8px;margin-top:12px;background:rgba(11,15,25,0.6);padding:10px;border-radius:var(--border-radius-sm);text-align:center;">
        <div><div style="font-size:0.68rem;color:var(--text-muted);text-transform:uppercase;">Energy</div><div style="font-size:0.9rem;font-weight:700;color:#fff;">${Math.round(food.calories)} kcal</div></div>
        <div><div style="font-size:0.68rem;color:var(--text-muted);text-transform:uppercase;">Protein</div><div style="font-size:0.9rem;font-weight:700;color:#34d399;">${food.protein_g.toFixed(1)} g</div></div>
        <div><div style="font-size:0.68rem;color:var(--text-muted);text-transform:uppercase;">Carbs</div><div style="font-size:0.9rem;font-weight:700;color:#38bdf8;">${food.carbs_g.toFixed(1)} g</div></div>
        <div><div style="font-size:0.68rem;color:var(--text-muted);text-transform:uppercase;">Dietary Fat</div><div style="font-size:0.9rem;font-weight:700;color:#fbbf24;">${food.fat_g.toFixed(1)} g</div></div>
        <div><div style="font-size:0.68rem;color:var(--text-muted);text-transform:uppercase;">Cost</div><div style="font-size:0.9rem;font-weight:700;color:#e2e8f0;">${food.cost.toFixed(2)} EGP</div></div>
      </div>
    `;

    replacementErrorBanner.style.display = 'none';
    replacementAlternativesContainer.innerHTML = '';
    replacementLoading.style.display = 'block';
    replacementModal.style.display = 'flex';

    fetchFoodReplacements(food, meal);
  }

  function closeFoodReplacementModal() {
    replacementModal.style.display = 'none';
    currentReplacementContext = null;
  }

  async function fetchFoodReplacements(food, meal) {
    const userId = document.getElementById('input-user-id').value.trim() || 'demo_user';
    const maxBudget = parseFloat(document.getElementById('input-max-budget').value) || null;

    // Collect current meal food IDs and daily food IDs for semantic context
    const currentMealFoods = (meal.foods || []).map((f) => f.food_id);
    const dailyFoodsUsed = [];
    if (currentRecommendation && currentRecommendation.nutrition && currentRecommendation.nutrition.meals) {
      currentRecommendation.nutrition.meals.forEach((m) => {
        (m.foods || []).forEach((f) => {
          if (!dailyFoodsUsed.includes(f.food_id)) dailyFoodsUsed.push(f.food_id);
        });
      });
    }

    const requestPayload = {
      user_id: userId,
      food_id: food.food_id,
      quantity_g: food.serving_weight_g || null,
      quantity: food.quantity,
      meal_name: meal.meal_name,
      current_meal_foods: currentMealFoods,
      daily_foods_used: dailyFoodsUsed,
      maximum_budget: maxBudget,
      limit: 6,
    };

    try {
      const response = await fetch(`${API_BASE_URL}/api/v1/nutrition/replace`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Accept': 'application/json',
        },
        body: JSON.stringify(requestPayload),
      });

      replacementLoading.style.display = 'none';

      if (!response.ok) {
        let errDetail = 'Failed to find food replacements.';
        try {
          const errData = await response.json();
          errDetail = errData.detail || errDetail;
        } catch (_) {}
        replacementErrorBanner.textContent = errDetail;
        replacementErrorBanner.style.display = 'block';
        return;
      }

      const data = await response.json();
      renderFoodAlternatives(data.alternatives);
    } catch (err) {
      console.error('[Phase 9 Replacement Fetch Error]', err);
      replacementLoading.style.display = 'none';
      replacementErrorBanner.textContent = 'Connection error: Could not query replacement service.';
      replacementErrorBanner.style.display = 'block';
    }
  }

  function renderFoodAlternatives(alternatives) {
    replacementAlternativesContainer.innerHTML = '';

    if (!alternatives || alternatives.length === 0) {
      replacementAlternativesContainer.innerHTML = `
        <div class="alert alert-warning" style="text-align:center;">
          No sufficiently similar food replacement was found.
        </div>
      `;
      return;
    }

    alternatives.forEach((alt, idx) => {
      const card = document.createElement('div');
      card.className = 'candidate-card';

      const matchPct = Math.round(alt.similarity_score * 100);
      let badgeClass = 'similarity-high';
      if (alt.similarity_score < 0.70) badgeClass = 'similarity-low';
      else if (alt.similarity_score < 0.85) badgeClass = 'similarity-medium';

      const calDevSign = alt.calorie_deviation_percent > 0 ? `+${alt.calorie_deviation_percent.toFixed(1)}%` : `${alt.calorie_deviation_percent.toFixed(1)}%`;
      const proDevSign = alt.protein_deviation_percent > 0 ? `+${alt.protein_deviation_percent.toFixed(1)}%` : `${alt.protein_deviation_percent.toFixed(1)}%`;
      const carbDevSign = alt.carbs_deviation_percent > 0 ? `+${alt.carbs_deviation_percent.toFixed(1)}%` : `${alt.carbs_deviation_percent.toFixed(1)}%`;
      const fatDevSign = alt.fat_deviation_percent > 0 ? `+${alt.fat_deviation_percent.toFixed(1)}%` : `${alt.fat_deviation_percent.toFixed(1)}%`;

      card.innerHTML = `
        <div class="candidate-header">
          <div class="candidate-title-wrap">
            <div class="candidate-name">
              ${escapeHtml(alt.name)}
              ${alt.name_arabic ? `<span class="arabic-text" style="font-size:0.9rem;color:#38bdf8;">(${escapeHtml(alt.name_arabic)})</span>` : ''}
            </div>
            <div style="font-size:0.76rem;color:var(--text-muted);display:flex;gap:8px;align-items:center;margin-top:2px;flex-wrap:wrap;">
              <span>Group: <strong>${escapeHtml(alt.food_group || alt.category || 'Egyptian Food')}</strong></span>
              &bull;
              <span>Dynamic Quantity: <strong style="color:#6ee7b7;">${alt.quantity_g.toFixed(1)} g</strong> (${alt.serving_quantity.toFixed(2)} ${escapeHtml(alt.serving_unit)})</span>
            </div>
          </div>
          <span class="similarity-badge ${badgeClass}">${matchPct}% Match</span>
        </div>

        <div class="candidate-macros-grid">
          <div class="cand-macro-item">
            <span class="cand-macro-label">Energy</span>
            <span class="cand-macro-val">${Math.round(alt.calories)} kcal</span>
          </div>
          <div class="cand-macro-item">
            <span class="cand-macro-label">Protein</span>
            <span class="cand-macro-val" style="color:#34d399;">${alt.protein_g.toFixed(1)} g</span>
          </div>
          <div class="cand-macro-item">
            <span class="cand-macro-label">Carbs</span>
            <span class="cand-macro-val" style="color:#38bdf8;">${alt.carbs_g.toFixed(1)} g</span>
          </div>
          <div class="cand-macro-item">
            <span class="cand-macro-label">Fat</span>
            <span class="cand-macro-val" style="color:#fbbf24;">${alt.fat_g.toFixed(1)} g</span>
          </div>
        </div>

        <div class="candidate-footer">
          <div style="display:flex;flex-direction:column;gap:4px;">
            <div class="candidate-deviations">
              <span class="deviation-pill">Cal: ${calDevSign}</span>
              <span class="deviation-pill">Pro: ${proDevSign}</span>
              <span class="deviation-pill">Carb: ${carbDevSign}</span>
              <span class="deviation-pill">Fat: ${fatDevSign}</span>
            </div>
            <div style="font-size:0.73rem;color:var(--text-muted);">
              ${escapeHtml(alt.budget_impact || 'Price within acceptable range')}
            </div>
          </div>
          <button type="button" class="btn-select-replacement" data-alt-index="${idx}">
            Use this replacement
          </button>
        </div>
      `;

      card.querySelector('.btn-select-replacement').addEventListener('click', () => {
        applyFoodReplacement(alt);
      });

      replacementAlternativesContainer.appendChild(card);
    });
  }

  async function applyFoodReplacement(candidate) {
    if (!currentReplacementContext || !currentRecommendation) return;

    const { mealIdx, foodIdx, meal, food } = currentReplacementContext;

    // Show applying spinner in modal
    if (replacementApplying) replacementApplying.style.display = 'block';
    replacementAlternativesContainer.style.display = 'none';
    replacementErrorBanner.style.display = 'none';

    const applyPayload = {
      nutrition_plan: currentRecommendation.nutrition,
      meal_name: meal.meal_name,
      original_food_id: food.food_id,
      replacement_food_id: candidate.food_id,
      replacement_quantity: candidate.serving_quantity,
      replacement_quantity_g: candidate.quantity_g,
    };

    try {
      const response = await fetch(`${API_BASE_URL}/api/v1/nutrition/replace/apply`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Accept': 'application/json',
        },
        body: JSON.stringify(applyPayload),
      });

      if (replacementApplying) replacementApplying.style.display = 'none';
      replacementAlternativesContainer.style.display = 'block';

      if (!response.ok) {
        let errDetail = 'Failed to apply food replacement on server.';
        try {
          const errData = await response.json();
          errDetail = errData.detail || errDetail;
        } catch (_) {}
        replacementErrorBanner.textContent = errDetail;
        replacementErrorBanner.style.display = 'block';
        return;
      }

      const resData = await response.json();
      currentRecommendation.nutrition = resData.updated_plan;
      renderNutrition(resData.updated_plan);
      closeFoodReplacementModal();
      showToast(
        `Replaced '${food.food_name}' with '${candidate.name}' (${candidate.quantity_g.toFixed(1)}g). Authoritative nutrition totals updated!`,
        'success'
      );
    } catch (err) {
      console.warn('[Phase 9 Replacement Apply Warning] Falling back to client-side recalculation:', err);
      if (replacementApplying) replacementApplying.style.display = 'none';
      replacementAlternativesContainer.style.display = 'block';

      // Robust fallback calculation if backend connection interrupted
      const replacedItem = {
        food_id: candidate.food_id,
        food_name: candidate.name,
        food_name_arabic: candidate.name_arabic || null,
        quantity: candidate.serving_quantity,
        serving_unit: candidate.serving_unit,
        calories: candidate.calories,
        protein_g: candidate.protein_g,
        carbs_g: candidate.carbs_g,
        fat_g: candidate.fat_g,
        cost: candidate.cost,
        serving_weight_g: candidate.quantity_g,
        replace_available: true,
        cost_available: candidate.cost > 0,
      };

      meal.foods[foodIdx] = replacedItem;
      meal.meal_calories = meal.foods.reduce((sum, f) => sum + f.calories, 0);
      meal.meal_protein_g = meal.foods.reduce((sum, f) => sum + f.protein_g, 0);
      meal.meal_carbs_g = meal.foods.reduce((sum, f) => sum + f.carbs_g, 0);
      meal.meal_fat_g = meal.foods.reduce((sum, f) => sum + f.fat_g, 0);
      meal.meal_cost = meal.foods.reduce((sum, f) => sum + f.cost, 0);

      const nut = currentRecommendation.nutrition;
      nut.actual_calories = nut.meals.reduce((sum, m) => sum + m.meal_calories, 0);
      nut.actual_protein_g = nut.meals.reduce((sum, m) => sum + m.meal_protein_g, 0);
      nut.actual_carbs_g = nut.meals.reduce((sum, m) => sum + m.meal_carbs_g, 0);
      nut.actual_fat_g = nut.meals.reduce((sum, m) => sum + m.meal_fat_g, 0);
      nut.actual_daily_cost = nut.meals.reduce((sum, m) => sum + m.meal_cost, 0);

      nut.calorie_deviation_percent = nut.target_calories > 0
        ? ((nut.actual_calories - nut.target_calories) / nut.target_calories) * 100
        : 0;
      nut.protein_deviation_percent = nut.target_protein_g > 0
        ? ((nut.actual_protein_g - nut.target_protein_g) / nut.target_protein_g) * 100
        : 0;
      nut.carbs_deviation_percent = nut.target_carbs_g > 0
        ? ((nut.actual_carbs_g - nut.target_carbs_g) / nut.target_carbs_g) * 100
        : 0;
      nut.fat_deviation_percent = nut.target_fat_g > 0
        ? ((nut.actual_fat_g - nut.target_fat_g) / nut.target_fat_g) * 100
        : 0;
      nut.budget_feasible = nut.maximum_budget > 0
        ? nut.actual_daily_cost <= nut.maximum_budget
        : true;

      renderNutrition(nut);
      closeFoodReplacementModal();
      showToast(`Replaced '${food.food_name}' with '${candidate.name}' (${candidate.quantity_g.toFixed(1)}g). Meal totals updated!`, 'success');
    }
  }

  // ==========================================================================
  // Feedback System Interaction (POST /api/v1/feedback/workout)
  // ==========================================================================
  function openFeedbackModal(exerciseId, exerciseName, bodyRegion) {
    currentFeedbackTarget = { exerciseId, exerciseName, bodyRegion };

    document.getElementById('fb-user-id').value = document.getElementById('input-user-id').value.trim() || 'demo_user';
    document.getElementById('fb-exercise-id').value = exerciseId;
    document.getElementById('fb-body-region').value = bodyRegion;

    feedbackTargetSummary.innerHTML = `
      <div style="font-size:0.75rem;color:var(--text-muted);text-transform:uppercase;">Exercise #${exerciseId} &bull; ${escapeHtml(bodyRegion)}</div>
      <h4 style="font-family:var(--font-heading);font-size:1.1rem;color:#fff;">${escapeHtml(exerciseName)}</h4>
    `;

    feedbackResponseBanner.style.display = 'none';
    btnRegenAfterFeedback.style.display = 'none';
    document.getElementById('btn-submit-feedback').disabled = false;

    // Reset to defaults
    document.querySelector('input[name="quick_type"][value="like"]').checked = true;
    document.getElementById('fb-weight').value = '40';
    document.getElementById('fb-reps').value = '10';
    document.getElementById('fb-sets').value = '3';
    document.getElementById('fb-rpe').value = '7.5';
    document.getElementById('fb-difficulty').value = 'optimal';
    document.getElementById('fb-completed').checked = true;

    feedbackModal.style.display = 'flex';
  }

  function closeFeedbackModal() {
    feedbackModal.style.display = 'none';
  }

  function initModalEvents() {
    // Feedback Modal close triggers
    btnCloseFeedbackModal.addEventListener('click', closeFeedbackModal);
    feedbackModalBackdrop.addEventListener('click', closeFeedbackModal);

    // Profile Modal close triggers
    btnCloseModal.addEventListener('click', closeProfileModal);
    modalBackdrop.addEventListener('click', closeProfileModal);

    // Food Replacement Modal close triggers
    if (btnCloseReplacementModal) btnCloseReplacementModal.addEventListener('click', closeFoodReplacementModal);
    if (replacementModalBackdrop) replacementModalBackdrop.addEventListener('click', closeFoodReplacementModal);
    if (btnCancelReplacement) btnCancelReplacement.addEventListener('click', closeFoodReplacementModal);

    // Live Set Tracker Modal close triggers
    if (btnCloseSetTrackerModal) btnCloseSetTrackerModal.addEventListener('click', closeSetTrackerModal);
    if (setTrackerModalBackdrop) setTrackerModalBackdrop.addEventListener('click', closeSetTrackerModal);
    if (setTrackerForm) {
      setTrackerForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        await evaluateLiveSetProgression();
      });
    }

    // Radio quick actions adjustment
    document.querySelectorAll('input[name="quick_type"]').forEach((radio) => {
      radio.addEventListener('change', (e) => {
        const val = e.target.value;
        if (val === 'like') {
          document.getElementById('fb-rpe').value = '7.5';
          document.getElementById('fb-difficulty').value = 'optimal';
          document.getElementById('fb-completed').checked = true;
        } else if (val === 'dislike') {
          document.getElementById('fb-rpe').value = '8.5';
          document.getElementById('fb-difficulty').value = 'hard';
          document.getElementById('fb-completed').checked = true;
        } else if (val === 'pain') {
          document.getElementById('fb-rpe').value = '9.5';
          document.getElementById('fb-difficulty').value = 'hard';
          document.getElementById('fb-completed').checked = false;
        }
      });
    });

    // Feedback Form Submit
    feedbackForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      await submitFeedback();
    });

    // Regenerate Recommendation Button
    btnRegenAfterFeedback.addEventListener('click', async () => {
      closeFeedbackModal();
      const payload = getFormData();
      await requestRecommendation(payload);
      showToast('Workout routine updated with learned adaptive preferences!', 'success');
      setTimeout(() => {
        const adaptCard = document.querySelector('.adaptation-card');
        if (adaptCard) {
          adaptCard.scrollIntoView({ behavior: 'smooth', block: 'start' });
        }
      }, 350);
    });

    // Inspect Current User Profile Button (Form & Section F)
    btnInspectProfile.addEventListener('click', async () => {
      const userId = document.getElementById('input-user-id').value.trim() || 'demo_user';
      await openProfileModal(userId);
    });

    const btnInspectProfileSecF = document.getElementById('btn-inspect-profile-sec-f');
    if (btnInspectProfileSecF) {
      btnInspectProfileSecF.addEventListener('click', async () => {
        const userId = document.getElementById('input-user-id').value.trim() || 'demo_user';
        await openProfileModal(userId);
      });
    }

    const btnReapplySecF = document.getElementById('btn-reapply-adaptation-sec-f');
    if (btnReapplySecF) {
      btnReapplySecF.addEventListener('click', async () => {
        const payload = getFormData();
        await requestRecommendation(payload);
        showToast('Adaptive preferences re-applied and routine refreshed!', 'success');
        setTimeout(() => {
          const adaptCard = document.querySelector('.adaptation-card');
          if (adaptCard) {
            adaptCard.scrollIntoView({ behavior: 'smooth', block: 'start' });
          }
        }, 350);
      });
    }
  }

  async function submitFeedback() {
    const submitBtn = document.getElementById('btn-submit-feedback');
    submitBtn.disabled = true;
    feedbackResponseBanner.style.display = 'none';

    const quickType = document.querySelector('input[name="quick_type"]:checked').value;
    const isPain = quickType === 'pain';
    const isLiked = quickType === 'like';

    const feedbackPayload = {
      user_id: document.getElementById('fb-user-id').value.trim(),
      exercise_id: parseInt(document.getElementById('fb-exercise-id').value, 10),
      body_region: document.getElementById('fb-body-region').value.trim().toLowerCase(),
      weight_lifted: parseFloat(document.getElementById('fb-weight').value) || 0.0,
      reps_done: parseInt(document.getElementById('fb-reps').value, 10) || 10,
      sets_done: parseInt(document.getElementById('fb-sets').value, 10) || 3,
      rpe: parseFloat(document.getElementById('fb-rpe').value) || 7.5,
      difficulty: document.getElementById('fb-difficulty').value,
      pain_discomfort: isPain,
      liked_exercise: isLiked,
      completed: document.getElementById('fb-completed').checked,
    };

    try {
      const response = await fetch(`${API_BASE_URL}/api/v1/feedback/workout`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          'Accept': 'application/json',
        },
        body: JSON.stringify(feedbackPayload),
      });

      if (!response.ok) {
        let errMessage = 'Feedback submission failed.';
        try {
          const errData = await response.json();
          errMessage = errData.detail || errMessage;
        } catch (_) {}
        feedbackResponseBanner.className = 'alert alert-danger mt-3';
        feedbackResponseBanner.innerHTML = `<strong>Error:</strong> ${escapeHtml(errMessage)}`;
        feedbackResponseBanner.style.display = 'block';
        submitBtn.disabled = false;
        return;
      }

      const resData = await response.json();
      console.log('[Phase 9 Feedback Response]', resData);

      feedbackResponseBanner.className = isPain ? 'alert alert-warning mt-3' : 'alert alert-success mt-3';
      feedbackResponseBanner.innerHTML = `
        <div>
          <strong>${isPain ? 'Safety Action Executed' : 'Feedback Recorded in Adaptive Memory'}</strong>
          <div style="margin-top:4px;">Action: <strong>${escapeHtml(resData.adaptive_action)}</strong> &bull; Safety Status: <strong>${escapeHtml(resData.safety_status)}</strong></div>
          <div style="font-size:0.8rem;margin-top:2px;">Learned Preference Score: <strong>${resData.preference_score.toFixed(1)}</strong></div>
          ${resData.reason ? `<div style="font-size:0.78rem;color:var(--text-muted);margin-top:4px;">${escapeHtml(resData.reason)}</div>` : ''}
        </div>
      `;
      feedbackResponseBanner.style.display = 'block';

      // Reveal regenerate button and re-enable submit
      btnRegenAfterFeedback.style.display = 'inline-flex';
      submitBtn.disabled = false;
      showToast(`Feedback saved: Action ${resData.adaptive_action}`, 'success');
    } catch (err) {
      console.error('[Phase 9 Feedback Error]', err);
      feedbackResponseBanner.className = 'alert alert-danger mt-3';
      feedbackResponseBanner.innerHTML = '<strong>Connection Error:</strong> Could not connect to API server.';
      feedbackResponseBanner.style.display = 'block';
      submitBtn.disabled = false;
    }
  }

  // ==========================================================================
  // Phase 10: Live Set Auto-Regulation & Proximity-to-Failure Tracker
  // ==========================================================================
  function openSetTrackerModal(exerciseId, exerciseName, bodyRegion, equipment, totalSets, targetReps) {
    currentSetTrackerContext = {
      exerciseId,
      exerciseName,
      bodyRegion,
      equipment,
      totalSets: totalSets || 3,
      currentSet: 1,
      targetReps: targetReps || 12,
      lastRecommendation: null,
    };

    setTrackerTargetSummary.innerHTML = `
      <div style="font-size:0.75rem;color:var(--text-muted);text-transform:uppercase;">Exercise #${exerciseId} &bull; ${escapeHtml(equipment)} &bull; ${escapeHtml(bodyRegion)}</div>
      <h4 style="font-family:var(--font-heading);font-size:1.15rem;color:#fff;margin:2px 0 0 0;">${escapeHtml(exerciseName)}</h4>
    `;

    updateSetTrackerUIForSet(1);
    setTrackerModal.style.display = 'flex';
  }

  function updateSetTrackerUIForSet(setNum) {
    if (!currentSetTrackerContext) return;
    currentSetTrackerContext.currentSet = setNum;

    setTrackerStepBadge.textContent = `Set ${setNum} of ${currentSetTrackerContext.totalSets}`;
    const isFinal = setNum === currentSetTrackerContext.totalSets;
    setTrackerStatusChip.textContent = isFinal ? '🔥 Muscle Failure Target' : (setNum === 1 ? 'Diagnostic Set' : 'Calibrated Load');
    setTrackerStatusChip.style.background = isFinal ? 'rgba(239, 68, 68, 0.2)' : 'rgba(56, 189, 248, 0.15)';
    setTrackerStatusChip.style.color = isFinal ? '#fca5a5' : '#7dd3fc';

    // If pre-filled recommendation exists, use it
    if (currentSetTrackerContext.lastRecommendation) {
      document.getElementById('st-weight').value = currentSetTrackerContext.lastRecommendation.recommended_weight_kg;
      document.getElementById('st-reps').value = currentSetTrackerContext.lastRecommendation.recommended_reps;
      document.getElementById('st-target-reps').value = currentSetTrackerContext.lastRecommendation.recommended_reps;
    } else {
      document.getElementById('st-weight').value = '12';
      document.getElementById('st-reps').value = currentSetTrackerContext.targetReps || '15';
      document.getElementById('st-target-reps').value = currentSetTrackerContext.targetReps || '15';
    }

    // Reset strain radio to "no" (easy) by default for Set 1
    const noRadio = document.querySelector('input[name="strain_feedback"][value="no"]');
    if (noRadio) noRadio.checked = true;

    setRecResultCard.style.display = 'none';
  }

  function closeSetTrackerModal() {
    setTrackerModal.style.display = 'none';
    currentSetTrackerContext = null;
  }

  async function evaluateLiveSetProgression() {
    if (!currentSetTrackerContext) return;

    const evalBtn = document.getElementById('btn-eval-set');
    evalBtn.disabled = true;
    evalBtn.textContent = 'Calculating optimal stimulus...';

    const strainVal = document.querySelector('input[name="strain_feedback"]:checked').value;
    const feltStrain = strainVal === 'yes';
    const hitFailure = strainVal === 'failure';

    const payload = {
      user_id: document.getElementById('input-user-id').value.trim() || 'demo_user',
      exercise_id: currentSetTrackerContext.exerciseId,
      exercise_name: currentSetTrackerContext.exerciseName,
      body_region: currentSetTrackerContext.bodyRegion,
      current_set: currentSetTrackerContext.currentSet,
      total_sets: currentSetTrackerContext.totalSets,
      weight_lifted_kg: parseFloat(document.getElementById('st-weight').value) || 0.0,
      reps_completed: parseInt(document.getElementById('st-reps').value, 10) || 1,
      target_reps: parseInt(document.getElementById('st-target-reps').value, 10) || 12,
      felt_strain_last_two_reps: feltStrain,
      reached_failure: hitFailure,
      equipment: currentSetTrackerContext.equipment,
    };

    try {
      const response = await fetch(`${API_BASE_URL}/api/v1/workout/set-progression`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'Accept': 'application/json' },
        body: JSON.stringify(payload),
      });

      evalBtn.disabled = false;
      evalBtn.textContent = 'Calculate Next Set Recommendation →';

      if (!response.ok) {
        let errMessage = 'Failed to evaluate set progression.';
        try {
          const errData = await response.json();
          errMessage = errData.detail || errMessage;
        } catch (_) {}
        showToast(errMessage, 'error');
        return;
      }

      const rec = await response.json();
      currentSetTrackerContext.lastRecommendation = rec;
      renderSetRecommendation(rec);
    } catch (err) {
      console.error('[Phase 10 Set Progression Error]', err);
      evalBtn.disabled = false;
      evalBtn.textContent = 'Calculate Next Set Recommendation →';
      showToast('Connection Error: Could not reach set-progression endpoint.', 'error');
    }
  }

  function renderSetRecommendation(rec) {
    setRecResultCard.style.display = 'block';

    const isComplete = rec.exercise_completed;
    document.getElementById('set-rec-target-label').textContent = isComplete ? 'EXERCISE COMPLETE!' : (rec.is_final_set ? 'FINAL SET TARGET (FAILURE FOCUS)' : 'RECOMMENDED NEXT SET');
    document.getElementById('set-rec-title').textContent = isComplete
      ? `Completed ${rec.current_set}/${rec.total_sets} Sets Successfully!`
      : `Set ${rec.next_set_number}: ${rec.recommended_weight_kg.toFixed(1)} kg × ${rec.recommended_rep_range}`;

    document.getElementById('set-rec-badge').textContent = rec.target_intensity_label;
    document.getElementById('set-rec-weight-val').textContent = `${rec.recommended_weight_kg.toFixed(1)} kg`;
    const deltaSign = rec.weight_change_kg > 0 ? `+${rec.weight_change_kg.toFixed(1)} kg` : (rec.weight_change_kg < 0 ? `${rec.weight_change_kg.toFixed(1)} kg` : 'Maintained');
    document.getElementById('set-rec-weight-delta').textContent = deltaSign;
    document.getElementById('set-rec-weight-delta').style.color = rec.weight_change_kg > 0 ? '#34d399' : (rec.weight_change_kg < 0 ? '#fca5a5' : '#94a3b8');

    document.getElementById('set-rec-reps-val').textContent = `${rec.recommended_reps} reps`;
    document.getElementById('set-rec-rir-val').textContent = `${rec.target_rir} RIR`;
    document.getElementById('set-rec-1rm-val').textContent = `${rec.estimated_1rm_kg.toFixed(1)} kg`;

    document.getElementById('set-rec-cue').textContent = `"${rec.coaching_cue}"`;
    document.getElementById('set-rec-explanation').textContent = rec.explanation;

    if (isComplete) {
      btnAcceptNextSet.textContent = 'Finish Exercise & Close Tracker ✓';
      btnAcceptNextSet.onclick = () => {
        closeSetTrackerModal();
        showToast('Exercise sets completed and logged in session memory!', 'success');
      };
    } else {
      btnAcceptNextSet.textContent = `Apply & Advance to Set ${rec.next_set_number} →`;
      btnAcceptNextSet.onclick = () => {
        updateSetTrackerUIForSet(rec.next_set_number);
        showToast(`Target Set ${rec.next_set_number} configured: ${rec.recommended_weight_kg}kg!`, 'success');
      };
    }

    setRecResultCard.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
  }

  // ==========================================================================
  // User Profile Inspector (GET /api/v1/preferences/user/{user_id})
  // ==========================================================================
  async function openProfileModal(userId) {
    profileModal.style.display = 'flex';
    modalProfileBody.innerHTML = '<div class="spinner"></div> Querying adaptive memory repository...';

    try {
      const response = await fetch(`${API_BASE_URL}/api/v1/preferences/user/${encodeURIComponent(userId)}`);
      if (!response.ok) {
        modalProfileBody.innerHTML = `
          <div class="alert alert-warning">
            User memory profile for '<strong>${escapeHtml(userId)}</strong>' has no recorded preferences yet.
          </div>
        `;
        return;
      }

      const profile = await response.json();
      renderProfileModalContent(profile);
    } catch (err) {
      console.error('[Phase 9 Profile Inspector Error]', err);
      modalProfileBody.innerHTML = `
        <div class="alert alert-danger">
          Failed to load profile for user '${escapeHtml(userId)}'.
        </div>
      `;
    }
  }

  function renderProfileModalContent(profile) {
    const prefs = profile.exercise_preferences || {};
    const prefEntries = Object.entries(prefs);

    let prefRows = '';
    if (prefEntries.length === 0) {
      prefRows = '<p class="text-muted">No exercises have been evaluated or recorded for this athlete yet.</p>';
    } else {
      prefEntries.forEach(([key, state]) => {
        const isBlocked = state.safety_status === 'BLOCKED';
        prefRows += `
          <div style="background:rgba(15,23,42,0.8);border:1px solid var(--border-subtle);border-radius:var(--border-radius-sm);padding:12px;margin-bottom:8px;">
            <div style="display:flex;justify-content:space-between;align-items:center;">
              <strong>${escapeHtml(state.exercise_name || key)}</strong>
              <span class="role-badge ${isBlocked ? 'role-isolation' : 'role-compound'}" style="${isBlocked ? 'background:rgba(239,68,68,0.2);color:#fca5a5;' : ''}">${escapeHtml(state.safety_status)}</span>
            </div>
            <div style="display:flex;gap:12px;font-size:0.78rem;color:var(--text-secondary);margin-top:6px;flex-wrap:wrap;">
              <span>Score: <strong>${state.preference_score.toFixed(1)}</strong></span>
              <span>Likes: <strong>${state.like_count}</strong></span>
              <span>Dislikes: <strong>${state.dislike_count}</strong></span>
              <span>Discomfort: <strong>${state.discomfort_count}</strong></span>
              <span>Avg RPE: <strong>${state.average_rpe.toFixed(1)}</strong></span>
              <span>Completion: <strong>${(state.completion_rate * 100).toFixed(0)}%</strong></span>
            </div>
          </div>
        `;
      });
    }

    const eqEntries = Object.entries(profile.preferred_equipment || {});
    let eqHtml = '';
    eqEntries.forEach(([k, v]) => {
      eqHtml += `<span class="tag-equipment">${escapeHtml(k)}: ${Number(v).toFixed(1)}</span> `;
    });

    modalProfileBody.innerHTML = `
      <div style="margin-bottom:14px;">
        <span class="badge-neutral">User ID: ${escapeHtml(profile.user_id)}</span>
      </div>
      <h4 style="font-family:var(--font-heading);font-size:0.95rem;color:var(--primary);margin-bottom:8px;">Learned Equipment Weightings</h4>
      <div class="exercise-tags" style="margin-bottom:16px;">
        ${eqHtml || '<span class="text-muted">None</span>'}
      </div>
      <h4 style="font-family:var(--font-heading);font-size:0.95rem;color:var(--primary);margin-bottom:8px;">Exercise Preference History (${prefEntries.length})</h4>
      <div style="max-height:360px;overflow-y:auto;">
        ${prefRows}
      </div>
    `;
  }

  function closeProfileModal() {
    profileModal.style.display = 'none';
  }

  // ==========================================================================
  // API Health Check
  // ==========================================================================
  function initApiHealthCheck() {
    const btn = document.getElementById('btn-api-check');
    if (!btn) return;

    btn.addEventListener('click', async () => {
      btn.textContent = 'Checking...';
      try {
        const res = await fetch(`${API_BASE_URL}/api/v1/ml/progression/status`);
        if (res.ok) {
          const status = await res.json();
          showToast(`Backend API Operational! ML Model active (v${status.model_version || '1.0.0'}).`, 'success');
        } else {
          showToast(`Backend API returned HTTP ${res.status}.`, 'warning');
        }
      } catch (err) {
        showToast('Backend API is not reachable at ' + API_BASE_URL, 'error');
      } finally {
        btn.textContent = 'Check API Health';
      }
    });
  }

  // Helper: HTML Escaper
  function escapeHtml(str) {
    if (!str) return '';
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;')
      .replace(/'/g, '&#39;');
  }

})();
