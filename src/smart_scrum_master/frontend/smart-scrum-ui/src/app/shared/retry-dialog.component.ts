import { Component, Inject } from '@angular/core';
import { CommonModule } from '@angular/common';
import { MatDialogModule, MatDialogRef, MAT_DIALOG_DATA } from '@angular/material/dialog';
import { MatButtonModule } from '@angular/material/button';
import { MatIconModule } from '@angular/material/icon';

export interface RetryDialogData {
  title: string;
  message: string;
  error: string;
  retryCount?: number;
}

@Component({
  selector: 'app-retry-dialog',
  standalone: true,
  imports: [
    CommonModule,
    MatDialogModule,
    MatButtonModule,
    MatIconModule
  ],
  template: `
    <h2 mat-dialog-title>
      <mat-icon color="warn">error</mat-icon>
      {{ data.title }}
    </h2>
    <mat-dialog-content>
      <p>{{ data.message }}</p>
      <div class="error-details">
        <strong>Error:</strong>
        <p class="error-text">{{ data.error }}</p>
      </div>
      <p *ngIf="data.retryCount && data.retryCount > 0" class="retry-info">
        Previous retry attempts: {{ data.retryCount }}
      </p>
    </mat-dialog-content>
    <mat-dialog-actions align="end">
      <button mat-button (click)="onCancel()">Cancel</button>
      <button mat-raised-button color="primary" (click)="onRetry()">
        <mat-icon>refresh</mat-icon>
        Retry
      </button>
    </mat-dialog-actions>
  `,
  styles: [`
    .error-details {
      margin: 16px 0;
      padding: 12px;
      background-color: #ffebee;
      border-radius: 4px;
    }
    
    .error-text {
      margin: 8px 0 0 0;
      color: #c62828;
      font-family: monospace;
      font-size: 12px;
    }
    
    .retry-info {
      margin-top: 12px;
      color: #666;
      font-size: 14px;
    }
    
    mat-icon {
      vertical-align: middle;
      margin-right: 8px;
    }
  `]
})
export class RetryDialogComponent {
  constructor(
    public dialogRef: MatDialogRef<RetryDialogComponent>,
    @Inject(MAT_DIALOG_DATA) public data: RetryDialogData
  ) {}

  onCancel(): void {
    this.dialogRef.close(false);
  }

  onRetry(): void {
    this.dialogRef.close(true);
  }
}
