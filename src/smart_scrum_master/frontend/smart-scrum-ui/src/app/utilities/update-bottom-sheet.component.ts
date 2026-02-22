import { Component, Inject } from '@angular/core';
import { MAT_BOTTOM_SHEET_DATA, MatBottomSheetModule } from '@angular/material/bottom-sheet';
import { MatListModule } from '@angular/material/list';
import { CommonModule } from '@angular/common';
import { MatIconModule } from '@angular/material/icon';

@Component({
  selector: 'app-update-bottom-sheet',
  standalone: true,
  imports: [CommonModule, MatListModule, MatBottomSheetModule, MatIconModule],
  template: `
    <div class="create-heading">
      <span>{{ data.heading }}</span>
    </div>

    <!-- Show error message if 'error' is passed -->
    <div *ngIf="data.error; else ticketList" class="error-message">
      {{ data.error }}
    </div>

    <!-- Show ticket list if no error -->
    <ng-template #ticketList>
      <mat-nav-list *ngIf="data.tickets && data.tickets.length > 0">
        <mat-list-item *ngFor="let item of data.tickets">
          <mat-icon color="primary" style="color:green;">check_circle</mat-icon>
          &nbsp;{{ item.ticketId }} - {{ item.title }}
        </mat-list-item>
      </mat-nav-list>
    </ng-template>
  `,
  styles: [`

    .sheet-container {
      max-height: 100px;
      display: flex;
      flex-direction: column;
    }

    .create-heading {
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 10px;
      font-size: 1.2rem;
      font-weight: bold;
      color: #3f51b5;
      margin-bottom: 10px;
    }

    .error-heading {
      color: #f44336;
    }

    .error-message {
      color: #f44336;
      text-align: center;
      font-weight: bold;
      padding: 10px;
    }

    .scrollable-list {
      flex: 1;
      overflow-y: auto;
      padding: 0 10px;
    }

    mat-list-item {
      display: flex;
      align-items: center;
      font-size: 0.95rem;
    }
  `]
})
export class UpdateBottomSheetComponent {
  constructor(@Inject(MAT_BOTTOM_SHEET_DATA) public data: { heading: string, tickets?: { ticketId: string, title: string }[], error?: string }) {}
}
