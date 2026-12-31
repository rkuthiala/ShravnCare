export const ROUTE_ROLES = {
  care: ["care_coordinator", "institution_admin", "hospital_group_admin", "master_admin", "platform_ops"],
  homeAudit: ["care_coordinator", "institution_admin", "hospital_group_admin", "master_admin", "platform_ops"],
  career: ["care_coordinator", "institution_admin", "hospital_group_admin", "master_admin", "platform_ops"],
  ledgers: ["platform_finance", "institution_admin", "hospital_group_admin", "master_admin", "platform_ops"],
  institution: ["institution_admin", "hospital_group_admin", "platform_finance", "master_admin"],
  masterAdmin: ["master_admin", "platform_finance"],
  privacy: ["customer", "care_coordinator", "institution_admin", "hospital_group_admin", "master_admin", "platform_ops", "platform_finance"],
} as const;
