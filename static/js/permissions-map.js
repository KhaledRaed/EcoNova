// Permissions definition
const PERM = {
    // Categories
    VIEW_ANOMALIES: "VIEW_ANOMALIES",
    VIEW_EXPENSES: "VIEW_EXPENSES",
    VIEW_INCOME: "VIEW_INCOME",
    VIEW_PREDICTIONS: "VIEW_PREDICTIONS",

    // Anomalies charts
    ANOM_EXPENSES_HEATMAP: "VIEW_ANOMALIES_EXPENSES_HEATMAP",
    ANOM_INCOME_HEATMAP: "VIEW_ANOMALIES_INCOME_HEATMAP",

    // Expenses charts
    EXP_BAR_1: "VIEW_EXPENSES_BAR_1",
    EXP_BAR_2: "VIEW_EXPENSES_BAR_2",
    EXP_BAR_3: "VIEW_EXPENSES_BAR_3",
    EXP_BAR_LINE: "VIEW_EXPENSES_BAR_LINE",
    EXP_LINE: "VIEW_EXPENSES_LINE",

    // Income charts
    INC_BAR: "VIEW_INCOME_BAR",
    INC_BAR_LINE: "VIEW_INCOME_BAR_LINE",
    INC_LINE: "VIEW_INCOME_LINE",

    // Predictions charts
    PRED_CO2: "VIEW_PRED_CO2",
    PRED_EXPENSES: "VIEW_PRED_EXPENSES",
    PRED_INCOME: "VIEW_PRED_INCOME",
};

const ROLE_PERMISSIONS = {
    // 1) Admin:
    admin: Object.values(PERM),

    // 2) Data Analyst: 
    data_analyst: [
        PERM.VIEW_EXPENSES,
        PERM.VIEW_INCOME,
        PERM.VIEW_PREDICTIONS,

        PERM.EXP_BAR_1,
        PERM.EXP_BAR_2,
        PERM.EXP_BAR_3,
        PERM.EXP_BAR_LINE,
        PERM.EXP_LINE,

        PERM.INC_BAR,
        PERM.INC_BAR_LINE,
        PERM.INC_LINE,

        PERM.PRED_CO2,
        PERM.PRED_EXPENSES,
        PERM.PRED_INCOME,
    ],

    // 3) User (default):
    // Expenses: LineChart + BarChart3
    // Income: LineChart only
    user: [
        PERM.VIEW_EXPENSES,
        PERM.VIEW_INCOME,

        PERM.EXP_BAR_3,
        PERM.EXP_LINE,

        PERM.INC_LINE,
    ],
};
